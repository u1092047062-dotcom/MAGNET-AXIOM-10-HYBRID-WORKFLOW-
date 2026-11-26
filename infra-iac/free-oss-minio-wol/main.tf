# ==============================================================================
# Tier 1: FREE_OSS — OpenTofu Configuration (Zero Recurring Cost)
# Targets: Secondary High-RAM LAN/WireGuard Workstation (WoL) OR Free Cloud Tier
# ==============================================================================

terraform {
  required_version = ">= 1.6.0"
}

variable "worker_mesh_ip" {
  description = "WireGuard mesh IP of the secondary workstation or Free Tier node"
  type        = string
  default     = "10.66.0.10"
}

variable "worker_wol_mac" {
  description = "MAC address of the secondary LAN workstation for Wake-on-LAN"
  type        = string
  default     = "00:11:22:33:44:55"
}

variable "minio_bucket_name" {
  description = "Self-hosted MinIO S3 bucket name for forensic evidence and .mfdb cases"
  type        = string
  default     = "axiom-forensic-evidence"
}

output "tier_summary" {
  value = {
    profile             = "FREE_OSS"
    recurring_cost_eur  = 0.0
    storage_backend     = "local_minio"
    compute_backend     = "lan_wol_node"
    tunnel_backend      = "wireguard_native"
    worker_mesh_ip      = var.worker_mesh_ip
    minio_bucket        = var.minio_bucket_name
    public_rdp_exposed  = false
  }
}
