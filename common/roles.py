"""Role names. Each role is a Django group of the same name."""

# Inventory module
INVENTORY_MANAGER = "Inventory Manager"
WAREHOUSE_STAFF = "Warehouse Staff"

# Orders module
CUSTOMER = "Customer"
SALES_STAFF = "Sales Staff"
CUSTOMER_SERVICE = "Customer Service Staff"
OPERATIONS_MANAGER = "Operations Manager"

STAFF_ROLES = (WAREHOUSE_STAFF, SALES_STAFF, CUSTOMER_SERVICE, OPERATIONS_MANAGER, INVENTORY_MANAGER)
ALL_ROLES = (*STAFF_ROLES, CUSTOMER)
