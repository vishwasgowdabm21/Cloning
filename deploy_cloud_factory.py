import os
import subprocess
import json

def generate_azure_template():
    """Generates the main ARM (Azure Resource Manager) Template for the Rendering Cluster."""
    
    arm_template = {
        "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentTemplate.json#",
        "contentVersion": "1.0.0.0",
        "parameters": {
            "vmName": {
                "type": "string",
                "defaultValue": "ClawBotRenderer",
                "metadata": {
                    "description": "Name of the Azure Virtual Machine."
                }
            },
            "adminUsername": {
                "type": "string",
                "defaultValue": "clawadmin"
            },
            "adminPasswordOrKey": {
                "type": "securestring",
                "metadata": {
                    "description": "SSH Key or Password for the VM."
                }
            },
            "ubuntuOSVersion": {
                "type": "string",
                "defaultValue": "22_04-lts-gen2"
            },
            "vmSize": {
                "type": "string",
                "defaultValue": "Standard_F16s_v2",
                "metadata": {
                    "description": "Compute-Optimized 16 Core VM for parallel Remotion rendering."
                }
            }
        },
        "resources": [
            {
                "type": "Microsoft.Network/virtualNetworks",
                "apiVersion": "2021-02-01",
                "name": "ClawBotVNET",
                "location": "[resourceGroup().location]",
                "properties": {
                    "addressSpace": {
                        "addressPrefixes": [
                            "10.0.0.0/16"
                        ]
                    },
                    "subnets": [
                        {
                            "name": "default",
                            "properties": {
                                "addressPrefix": "10.0.0.0/24"
                            }
                        }
                    ]
                }
            },
            {
                "type": "Microsoft.Network/networkInterfaces",
                "apiVersion": "2021-02-01",
                "name": "[concat(parameters('vmName'), '-nic')]",
                "location": "[resourceGroup().location]",
                "dependsOn": [
                    "[resourceId('Microsoft.Network/virtualNetworks', 'ClawBotVNET')]"
                ],
                "properties": {
                    "ipConfigurations": [
                        {
                            "name": "ipconfig1",
                            "properties": {
                                "privateIPAllocationMethod": "Dynamic",
                                "subnet": {
                                    "id": "[resourceId('Microsoft.Network/virtualNetworks/subnets', 'ClawBotVNET', 'default')]"
                                }
                            }
                        }
                    ]
                }
            },
            {
                "type": "Microsoft.Compute/virtualMachines",
                "apiVersion": "2021-03-01",
                "name": "[parameters('vmName')]",
                "location": "[resourceGroup().location]",
                "dependsOn": [
                    "[resourceId('Microsoft.Network/networkInterfaces', concat(parameters('vmName'), '-nic'))]"
                ],
                "properties": {
                    "hardwareProfile": {
                        "vmSize": "[parameters('vmSize')]"
                    },
                    "osProfile": {
                        "computerName": "[parameters('vmName')]",
                        "adminUsername": "[parameters('adminUsername')]",
                        "linuxConfiguration": {
                            "disablePasswordAuthentication": False,
                            "ssh": {
                                "publicKeys": [
                                    {
                                        "path": "[concat('/home/', parameters('adminUsername'), '/.ssh/authorized_keys')]",
                                        "keyData": "[parameters('adminPasswordOrKey')]"
                                    }
                                ]
                            }
                        }
                    },
                    "storageProfile": {
                        "imageReference": {
                            "publisher": "Canonical",
                            "offer": "0001-com-ubuntu-server-jammy",
                            "sku": "[parameters('ubuntuOSVersion')]",
                            "version": "latest"
                        },
                        "osDisk": {
                            "createOption": "FromImage",
                            "managedDisk": {
                                "storageAccountType": "Premium_LRS"
                            }
                        }
                    },
                    "networkProfile": {
                        "networkInterfaces": [
                            {
                                "id": "[resourceId('Microsoft.Network/networkInterfaces', concat(parameters('vmName'), '-nic'))]"
                            }
                        ]
                    }
                }
            }
        ]
    }

    with open("azure_clawbot_renderer.json", "w") as f:
        json.dump(arm_template, f, indent=4)
    print("✅ Created Azure ARM Template: azure_clawbot_renderer.json")

def create_gcp_deployment():
    """Generates the Dockerfile and gcloud shell script for deploying the ClawBot Brain to Cloud Run."""
    
    dockerfile_content = """# Dockerfile for GCP Cloud Run Brain
FROM python:3.9-slim

# Set working directory
WORKDIR /app

# Copy the core dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the entire Claw Bot agent folder
COPY picasso_bot.py .
COPY research-agents/ ./research-agents/

# Set environment variables for GCP
ENV PORT 8080

# Command to run the bot/listener
CMD ["python", "picasso_bot.py"]
"""

    with open("Dockerfile.gcp", "w") as f:
        f.write(dockerfile_content)
    print("✅ Created GCP Dockerfile: Dockerfile.gcp")

    gcp_script = """#!/bin/bash
# GCP Cloud Run Deployment Script for ClawBot Brain

# Make sure you set your Project ID first!
# export CLOUDSDK_CONFIG="/Users/akshaye/Documents/Claw Bot/.gcloud_config"
# gcloud config set project YOUR_PROJECT_ID

echo "🚀 Building ClawBot Image in Google Cloud Build..."
gcloud builds submit --tag gcr.io/$(gcloud config get-value project)/clawbot-brain

echo "🌐 Deploying to Serverless Cloud Run..."
gcloud run deploy clawbot-brain \\
  --image gcr.io/$(gcloud config get-value project)/clawbot-brain \\
  --platform managed \\
  --region us-central1 \\
  --allow-unauthenticated \\
  --memory 1Gi \\
  --cpu 1

echo "✅ Deployment complete! Your ClawBot Brain is now running 24/7 on Google Cloud."
"""
    
    with open("deploy_gcp_brain.sh", "w") as f:
        f.write(gcp_script)
    os.chmod("deploy_gcp_brain.sh", 0o755)
    print("✅ Created GCP deployment script: deploy_gcp_brain.sh")

if __name__ == "__main__":
    generate_azure_template()
    create_gcp_deployment()
