terraform {
  required_providers {
    postgresql = {
      source = "cyrilgdn/postgresql"
      version = ">=1.15.0"
    }
  }
}

provider "postgresql" {
  host            = var.pg_host
  port            = var.pg_port
  username        = var.pg_admin_user
  password        = var.pg_admin_password
  sslmode         = "disable"
}

variable "pg_host" {}
variable "pg_port" { default = 5432 }
variable "pg_admin_user" {}
variable "pg_admin_password" {}
variable "tenant_dbname" {}
variable "tenant_username" {}
variable "tenant_password" {}

resource "postgresql_role" "tenant_user" {
  name     = var.tenant_username
  password = var.tenant_password
  login    = true
}

resource "postgresql_database" "tenant_db" {
  name  = var.tenant_dbname
  owner = postgresql_role.tenant_user.name
}
