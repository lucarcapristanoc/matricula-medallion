# ADR 004: Autenticación key-pair

- **Estado:** aceptado
- **Fecha:** 2026-12-05

## Contexto

Ninguna contraseña debe quedar en el código, en `.env` versionado ni en CI.

## Decisión

- Python (`conectar()`): carga la llave `.p8` con `cryptography` y la pasa en DER al conector.
- dbt (`profiles.yml`): `private_key_path` y `private_key_passphrase` (opcional) por `env_var()`.
- Terraform: `authenticator = "SNOWFLAKE_JWT"`.
- CI/CD: la llave viene del secreto `SNOWFLAKE_PRIVATE_KEY`, se escribe en `$RUNNER_TEMP` con `chmod 600` y se borra con `if: always()`.
- `.gitignore` excluye `*.p8`, `*.pem` y `.env`; pre-commit ejecuta `detect-private-key`.

## Consecuencias

- Rotar credenciales consiste en registrar una nueva llave pública con `ALTER USER … SET RSA_PUBLIC_KEY_2` y retirar la anterior.
