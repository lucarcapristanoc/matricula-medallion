{#-
    USA EXACTAMENTE EL ESQUEMA DECLARADO EN EL MODELO (SILVER, GOLD), EN MAYÚSCULAS
    Y SIN EL PREFIJO DEL TARGET. LOS ENTORNOS SE SEPARAN POR BASE, NO POR ESQUEMA.
-#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema | trim | upper }}
    {%- else -%}
        {{ custom_schema_name | trim | upper }}
    {%- endif -%}
{%- endmacro %}
