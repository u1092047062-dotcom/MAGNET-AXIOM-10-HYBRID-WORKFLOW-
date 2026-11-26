# ==============================================================================
# Tier 2: BUDGET_FINOPS — OpenTofu Configuration
# Storage: Cloudflare R2 / Backblaze B2 (Zero-Egress)
# Compute: AWS EC2 Spot (r6i.2xlarge / r6i.4xlarge) + Persistent Encrypted EBS
# Security: Zero public RDP (3389); WireGuard UDP 51820 mesh ingress only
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

variable "spot_instance_type" {
  type    = string
  default = "r6i.2xlarge"
}

variable "windows_axiom_ami_id" {
  description = "Private Golden AMI containing Magnet AXIOM 10 + WireGuard + Python 3.12"
  type        = string
  default     = "ami-REPLACE_WITH_GOLDEN_AXIOM10_AMI"
}

variable "wireguard_allowed_cidr" {
  description = "Your static home/office IP CIDR allowed to reach WireGuard UDP 51820"
  type        = string
  default     = "203.0.113.10/32"
}

variable "persistent_case_volume_gb" {
  description = "Encrypted persistent EBS volume mounted as E:\\AXIOM_Cases (preserved on Spot stop/eviction)"
  type        = number
  default     = 500
}

provider "aws" {
  region = var.aws_region
}

resource "aws_security_group" "axiom_budget_zero_trust" {
  name        = "axiom10-budget-zero-trust-sg"
  description = "Zero public RDP/WinRM; WireGuard mesh tunnel only"

  ingress {
    description = "WireGuard Zero-Trust Mesh UDP"
    from_port   = 51820
    to_port     = 51820
    protocol    = "udp"
    cidr_blocks = [var.wireguard_allowed_cidr]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_ebs_volume" "persistent_cases" {
  availability_zone = "${var.aws_region}a"
  size              = var.persistent_case_volume_gb
  type              = "gp3"
  encrypted         = true

  tags = {
    Name        = "axiom10-budget-persistent-cases"
    ForensicApp = "MagnetAXIOM10"
    Tier        = "BUDGET_FINOPS"
  }
}

resource "aws_instance" "axiom_spot_worker" {
  ami                    = var.windows_axiom_ami_id
  instance_type          = var.spot_instance_type
  availability_zone      = "${var.aws_region}a"
  vpc_security_group_ids = [aws_security_group.axiom_budget_zero_trust.id]

  instance_market_options {
    market_type = "spot"
    spot_options {
      spot_instance_type             = "persistent"
      instance_interruption_behavior = "stop"
    }
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = 150
    encrypted             = true
    delete_on_termination = true
  }

  tags = {
    Name        = "axiom10-budget-spot-worker"
    Tier        = "BUDGET_FINOPS"
    AutoStop    = "QuotaGuard-And-IdleSwitch"
  }
}

resource "aws_volume_attachment" "cases_attach" {
  device_name = "xvdf"
  volume_id   = aws_ebs_volume.persistent_cases.id
  instance_id = aws_instance.axiom_spot_worker.id
}

output "budget_worker_details" {
  value = {
    profile                = "BUDGET_FINOPS"
    instance_id            = aws_instance.axiom_spot_worker.id
    persistent_volume_id   = aws_ebs_volume.persistent_cases.id
    spot_interruption_mode = "stop_preserve_volume"
    public_rdp_exposed     = false
  }
}
