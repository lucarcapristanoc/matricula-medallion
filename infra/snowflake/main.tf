# Infraestructura Snowflake de matricula-medallion.
# Revisar siempre con `terraform plan` antes de aplicar.

terraform {
  required_version = ">= 1.5"
  required_providers {
    snowflake = {
      source  = "snowflakedb/snowflake"
      version = "= 1.0.5"
    }
  }
}

# Proveedor principal: crea bases, esquemas y warehouse.
provider "snowflake" {
  organization_name = var.organizacion
  account_name      = var.cuenta
  user              = var.usuario_terraform
  authenticator     = "SNOWFLAKE_JWT"
  private_key       = file(var.ruta_llave_privada)
  role              = "SYSADMIN"
}

# Proveedor de seguridad: crea el rol y otorga privilegios.
provider "snowflake" {
  alias             = "securityadmin"
  organization_name = var.organizacion
  account_name      = var.cuenta
  user              = var.usuario_terraform
  authenticator     = "SNOWFLAKE_JWT"
  private_key       = file(var.ruta_llave_privada)
  role              = "SECURITYADMIN"
}

locals {
  # Producto cartesiano base × esquema
  base_esquema = {
    for par in setproduct(var.bases, var.esquemas) :
    "${par[0]}.${par[1]}" => { base = par[0], esquema = par[1] }
  }
}

# ---------------------------------------------------------------- Bases y esquemas
resource "snowflake_database" "base" {
  for_each = var.bases
  name     = each.value
  comment  = "Matrícula medallion: entorno ${each.value}"
}

resource "snowflake_schema" "esquema" {
  for_each = local.base_esquema
  database = snowflake_database.base[each.value.base].name
  name     = each.value.esquema
  comment  = "Capa ${each.value.esquema}"
}

# ---------------------------------------------------------------- Warehouse
resource "snowflake_warehouse" "pruebas" {
  name                = var.warehouse
  warehouse_size      = "XSMALL"
  auto_suspend        = 60
  auto_resume         = "true"
  initially_suspended = true
  comment             = "Warehouse de pruebas del pipeline de matrícula"
}

# ---------------------------------------------------------------- Rol
resource "snowflake_account_role" "transformacion" {
  provider = snowflake.securityadmin
  name     = "ROL_TRANSFORMACION"
  comment  = "Rol del pipeline: ingesta, dbt y control"
}

resource "snowflake_grant_account_role" "transformacion_a_sysadmin" {
  provider         = snowflake.securityadmin
  role_name        = snowflake_account_role.transformacion.name
  parent_role_name = "SYSADMIN"
}

resource "snowflake_grant_account_role" "transformacion_a_usuario" {
  provider  = snowflake.securityadmin
  role_name = snowflake_account_role.transformacion.name
  user_name = var.usuario_pipeline
}

# ---------------------------------------------------------------- Grants
resource "snowflake_grant_privileges_to_account_role" "warehouse" {
  provider          = snowflake.securityadmin
  account_role_name = snowflake_account_role.transformacion.name
  privileges        = ["USAGE", "OPERATE"]
  on_account_object {
    object_type = "WAREHOUSE"
    object_name = snowflake_warehouse.pruebas.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "base" {
  for_each          = snowflake_database.base
  provider          = snowflake.securityadmin
  account_role_name = snowflake_account_role.transformacion.name
  privileges        = ["USAGE", "CREATE SCHEMA"]
  on_account_object {
    object_type = "DATABASE"
    object_name = each.value.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "esquema" {
  for_each          = snowflake_schema.esquema
  provider          = snowflake.securityadmin
  account_role_name = snowflake_account_role.transformacion.name
  privileges        = ["USAGE", "CREATE TABLE", "CREATE VIEW", "CREATE STAGE"]
  on_schema {
    schema_name = each.value.fully_qualified_name
  }
}

resource "snowflake_grant_privileges_to_account_role" "tablas_futuras" {
  for_each          = snowflake_schema.esquema
  provider          = snowflake.securityadmin
  account_role_name = snowflake_account_role.transformacion.name
  privileges        = ["SELECT", "INSERT", "UPDATE", "DELETE"]
  on_schema_object {
    future {
      object_type_plural = "TABLES"
      in_schema          = each.value.fully_qualified_name
    }
  }
}
