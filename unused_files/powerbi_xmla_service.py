import logging
import os

from sys import path
# Specify the path to the ADOMD.NET DLL
dll_path = 'C:\\Program Files\\Microsoft.NET\\ADOMD.NET\\160'
# Add the DLL path to the system path
from sys import path
path.append(dll_path)
# import pyadomd package
import logging
import os
#from pyadomd import Pyadomd

logger = logging.getLogger(__name__)

# ✅ Workspace and dataset names (taken from env variables)
#WorkspaceName = os.getenv("WorkspaceName")
#DatasetName = os.getenv("DatasetName")
#WorkspaceName = "PBI_Automation_Testing"
#DatasetName = "PBI_Sales_Performance_and_Customer_Review_Analysis"

# ✅ MSOLAP connection string (your signed-in Power BI account)


from app.auth_service import get_access_token
def execute_query(dax_query: str, WorkspaceName: str,DatasetName: str, limit: int = 1000) -> dict:
    """
    Run a DAX query against the Power BI XMLA endpoint.
    Returns results in a structured dict with column names.
    """

    # Specify the path to the ADOMD.NET DLL
    dll_path = 'C:\\Program Files\\Microsoft.NET\\ADOMD.NET\\160'
    # Add the DLL path to the system path
    path.append(dll_path)
    # import pyadomd package
    from pyadomd import Pyadomd
    # Get token
    token = get_access_token()

    logger = logging.getLogger(__name__)
    connection_string = (
    f"Data Source=powerbi://api.powerbi.com/v1.0/myorg/{WorkspaceName};"
    f"Initial Catalog={DatasetName};"
    f"User ID=;Password={token};" # Password is the Bearer token
    )
    try:
        results = []
        with Pyadomd(connection_string) as conn:
            cursor = conn.cursor()
            cursor.execute(dax_query)

            # Get column names
            columns = [col.name for col in cursor.description]

            # Fetch rows
            for row in cursor.fetchall():
                results.append(dict(zip(columns, row)))
            print(f"🔎 Running DAX on {workspace}/{dataset}:\n{dax_query}")

        return {
            "success": True,
            "row_count": len(results),
            "columns": columns,
            "data": results[:limit]  # Apply limit
        }

    except Exception as e:
        logger.error(f"❌ Error running DAX query: {e}")
        return {
            "success": False,
            "error": str(e),
            "data": []
        }


# ✅ Service wrapper (singleton pattern)
class PowerBIXMLAService:
    def execute_query(self, dax_query: str, WorkspaceName: str, DatasetName: str, limit: int = 1000) -> dict:
        return execute_query(dax_query, WorkspaceName, DatasetName, limit)


# Instantiate singleton service so imports work
powerbi_xmla_service = PowerBIXMLAService()

if __name__ == "__main__":
    import sys
    import json

    if len(sys.argv) < 2:
        print(json.dumps({"success": False, "error": "No DAX query provided"}))
        sys.exit(1)

    dax_query = sys.argv[1]

    # Execute the DAX query
    result = powerbi_xmla_service.execute_query(dax_query)

    # Convert datetime objects to string for JSON serialization
    print(json.dumps(result, default=str))

#------Unit Testing code snippets below------
# if __name__ == "__main__":
#     # Sample DAX query (replace with a real one from your dataset)
#     dax_query = """
# EVALUATE
# SUMMARIZECOLUMNS(
#     SALESDATA[REGION],
#     "Total Sales", SUM(SALESDATA[SALES]),
#     "Total Profit", SUM(SALESDATA[PROFIT])
# )
# """

#     result = powerbi_xmla_service.execute_query(dax_query)
#     if result["success"]:
#         print(f"Columns: {result['columns']}")
#         print("Data:")
#         for row in result["data"]:
#             print(row)
#     else:
#         print(f"Error: {result['error']}")
