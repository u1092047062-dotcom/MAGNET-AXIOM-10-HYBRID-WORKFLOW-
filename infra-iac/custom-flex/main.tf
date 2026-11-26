# ==============================================================================
# Tier 4: CUSTOM_FLEX — Modular Mix-and-Match OpenTofu Blueprint
# Allows combining any Storage, Compute, VM Tier, Tunnel, Examine & License mode
# ==============================================================================

terraform {
  required_version = ">= 1.6.0"
}

variable "storage_backend" {
  type    = string
  default = "cloudflare_r2"
  validation {
    condition     = contains(["local_minio", "cloudflare_r2", "backblaze_b2", "aws_s3", "azure_blob"], var.storage_backend)
    error_message = "Unsupported storage_backend."
  }
}

variable "compute_backend" {
  type    = string
  default = "hetzner_dedicated"
  validation {
    condition     = contains(["lan_wol_node", "aws_spot", "aws_ondemand", "azure_spot", "azure_ondemand", "hetzner_dedicated"], var.compute_backend)
    error_message = "Unsupported compute_backend."
  }
}

variable "vm_size_tier" {
  type    = string
  default = "standard_medium"
  validation {
    condition     = contains(["triage_small", "standard_medium", "heavy_pro"], var.vm_size_tier)
    error_message = "Unsupported vm_size_tier."
  }
}

variable "tunnel_backend" {
  type    = string
  default = "wireguard_native"
}

variable "examine_mode" {
  type    = string
  default = "remote_rdp_stream"
}

variable "license_mode" {
  type    = string
  default = "cloud_license_server"
}

output "custom_flex_matrix" {
  value = {
    profile            = "CUSTOM_FLEX"
    storage_backend    = var.storage_backend
    compute_backend    = var.compute_backend
    vm_size_tier       = var.vm_size_tier
    tunnel_backend     = var.tunnel_backend
    examine_mode       = var.examine_mode
    license_mode       = var.license_mode
    public_rdp_exposed = false
  }
}
