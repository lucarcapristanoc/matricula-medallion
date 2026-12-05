variable "organizacion" {
  description = "Nombre de la organización de Snowflake (organization_name)."
  type        = string
}

variable "cuenta" {
  description = "Nombre de la cuenta dentro de la organización (account_name)."
  type        = string
}

variable "usuario_terraform" {
  description = "Usuario con el que Terraform se autentica (key-pair)."
  type        = string
}

variable "ruta_llave_privada" {
  description = "Ruta a la llave privada .p8 del usuario de Terraform."
  type        = string
  sensitive   = true
}

variable "usuario_pipeline" {
  description = "Usuario de servicio del pipeline al que se asigna ROL_TRANSFORMACION."
  type        = string
}

variable "warehouse" {
  description = "Nombre del warehouse de pruebas."
  type        = string
  default     = "WH_PRUEBAS"
}

variable "bases" {
  description = "Bases por entorno (los entornos se separan por base, no por esquema)."
  type        = set(string)
  default     = ["MATRICULA_DEV", "MATRICULA_PROD"]
}

variable "esquemas" {
  description = "Esquemas medallion de cada base."
  type        = set(string)
  default     = ["BRONZE", "SILVER", "GOLD", "CONTROL"]
}
