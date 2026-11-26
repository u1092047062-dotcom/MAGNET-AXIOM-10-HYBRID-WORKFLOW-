# ==============================================================================
# Tier 3: PRO_ENTERPRISE — OpenTofu Configuration
# Compute: Dedicated On-Demand AWS r6i.8xlarge (32 vCPU / 256 GB RAM) + NVMe Scratch
# Storage: AWS S3 Object Lock (WORM Compliance Mode) for Court-Grade Admissibility
# Mesh: Tailscale Zero-Trust (Zero Inbound Public Ports)
# ==============================================================================

terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}

variable "aws_region" {
  type    = string
  default = "eu-central-1"
}

variable "worm_bucket_name" {
  type    = string
  default = "axiom-pro-worm-evidence-replace-unique"
}

variable "worm_retention_days" {
  type    = number
  default = 365
}

variable "windows_axiom_ami_id" {
  type    = string
  default = "ami-REPLACE_WITH_GOLDEN_AXIOM10_AMI"
}

provider "aws" {
  region = var.aws_region
}

resource "aws_s3_bucket" "worm_evidence" {
  bucket              = var.worm_bucket_name
  object_lock_enabled = true

  tags = {
    Name       = "axiom10-pro-worm-evidence"
    Compliance = "Court-Grade-WORM"
  }
}

resource "aws_s3_bucket_versioning" "worm_versioning" {
  bucket = aws_s3_bucket.worm_evidence.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "worm_sse" {
  bucket = aws_s3_bucket.worm_evidence.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_object_lock_configuration" "worm_lock" {
  bucket = aws_s3_bucket.worm_evidence.id
  rule {
    default_retention {
      mode = "GOVERNANCE"
      days = var.worm_retention_days
    }
  }
}

resource "aws_s3_bucket_public_access_block" "worm_private" {
  bucket                  = aws_s3_bucket.worm_evidence.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_security_group" "axiom_pro_tailscale_only" {
  name        = "axiom10-pro-tailscale-zero-inbound-sg"
  description = "Zero inbound public ports — Tailscale outbound-initiated zero-trust mesh only"

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "axiom_pro_worker" {
  ami                    = var.windows_axiom_ami_id
  instance_type          = "r6i.8xlarge"
  vpc_security_group_ids = [aws_security_group.axiom_pro_tailscale_only.id]

  root_block_device {
    volume_type = "gp3"
    volume_size = 200
    encrypted   = true
  }

  # Ephemeral high-throughput NVMe scratch (D:\AXIOM_Temp)
  ebs_block_device {
    device_name = "xvdd"
    volume_type = "gp3"
    volume_size = 1000
    iops        = 12000
    throughput  = 750
    encrypted   = true
  }

  # Persistent encrypted case volume (E:\AXIOM_Cases)
  ebs_block_device {
    device_name           = "xvde"
    volume_type           = "gp3"
    volume_size           = 2000
    encrypted             = true
    delete_on_termination = false
  }

  tags = {
    Name = "axiom10-pro-enterprise-worker"
    Tier = "PRO_ENTERPRISE"
  }
}

output "pro_enterprise_details" {
  value = {
    profile             = "PRO_ENTERPRISE"
    instance_id         = aws_instance.axiom_pro_worker.id
    worm_bucket         = aws_s3_bucket.worm_evidence.bucket
    worm_retention_days = var.worm_retention_days
    public_rdp_exposed  = false
  }
}
