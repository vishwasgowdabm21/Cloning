import os
import sys
import datetime
from azure.identity import DefaultAzureCredential
from azure.mgmt.costmanagement import CostManagementClient
from azure.mgmt.costmanagement.models import QueryDefinition, QueryDataset, QueryAggregation, QueryTimePeriod
from azure.mgmt.compute import ComputeManagementClient

# Environment Variables needed:
# AZURE_SUBSCRIPTION_ID - Your Azure subscription ID
# AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET (if running as a Service Principal)

SUBSCRIPTION_ID = os.getenv("AZURE_SUBSCRIPTION_ID")
SPEND_LIMIT_USD = 900.0  # Hard stop at $900

def get_current_cost(credential, subscription_id):
    client = CostManagementClient(credential)
    scope = f"subscriptions/{subscription_id}"
    
    # Calculate date range for the current month
    today = datetime.datetime.utcnow()
    start_date = today.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end_date = today.replace(hour=23, minute=59, second=59)

    # Query the total PreTaxCost
    query = QueryDefinition(
        type="Usage",
        timeframe="Custom",
        time_period=QueryTimePeriod(
            from_property=start_date,
            to=end_date
        ),
        dataset=QueryDataset(
            granularity="None",
            aggregation={
                "totalCost": QueryAggregation(name="PreTaxCost", function="Sum")
            }
        )
    )

    try:
        result = client.query.usage(scope, query)
        if result.rows and len(result.rows) > 0:
            # Azure returns rows. Typically row[0][0] is the sum
            return float(result.rows[0][0])
        return 0.0
    except Exception as e:
        print(f"Failed to fetch cost: {e}")
        return 0.0

def shutdown_all_vms(credential, subscription_id):
    """
    Shuts down (deallocates) all VMs in the subscription to stop compute billing.
    Note: Storage/Disk costs still apply for a shutdown VM, but they are minimal.
    """
    print("\n🚨 INITIATING EMERGENCY SHUTDOWN OF ALL VMS TO STOP CHARGES 🚨")
    compute_client = ComputeManagementClient(credential, subscription_id)
    
    vms = compute_client.virtual_machines.list_all()
    for vm in vms:
        # Extract resource group from the VM ID
        # Format: /subscriptions/.../resourceGroups/{rg}/providers/...
        rg_name = vm.id.split('/')[4]
        print(f"Deallocating VM: {vm.name} (Resource Group: {rg_name})")
        
        # Deallocating stops the VM compute billing structure
        compute_client.virtual_machines.begin_deallocate(rg_name, vm.name)
        
    print("All shutdown commands have been sent. VMs are spinning down.")

def main():
    if not SUBSCRIPTION_ID:
        print("Error: Please set the AZURE_SUBSCRIPTION_ID environment variable.")
        sys.exit(1)

    print(f"--- Azure Cost Guard ---")
    print(f"Time: {datetime.datetime.now()}")
    
    # Uses local Azure CLI login OR environment variables
    try:
        credential = DefaultAzureCredential()
        current_cost = get_current_cost(credential, SUBSCRIPTION_ID)
        
        print(f"Current Estimated Month Cost: ${current_cost:.2f} USD")
        
        if current_cost >= SPEND_LIMIT_USD:
            print(f"⚠️  WARNING: Spend limit of ${SPEND_LIMIT_USD} reached!")
            shutdown_all_vms(credential, SUBSCRIPTION_ID)
        else:
            remaining = SPEND_LIMIT_USD - current_cost
            print(f"✅ Usage is safe. Remaining until limit: ${remaining:.2f} USD")
            
    except Exception as e:
        print(f"Script encountered an error: {e}")

if __name__ == "__main__":
    main()
