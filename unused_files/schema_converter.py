# def convert_raw_schema_to_standard_format(raw_schema):
#     """
#     Convert raw schema format { "columns": ["Table[Column]", ...] }
#     into standard format { "tables": [{ "name": ..., "columns": [...] }] }
#     """
#     tables = {}
#     for col in raw_schema.get("columns", []):
#         if "[" in col and "]" in col:
#             table, column = col.split("[", 1)
#             table = table.strip()
#             column = column.rstrip("]").strip()
#             if table not in tables:
#                 tables[table] = {"name": table, "columns": []}
#             tables[table]["columns"].append({"name": column})

#     return {"tables": list(tables.values())}

from typing import Dict, List
import re

import re

def convert_raw_schema_to_standard_format(raw_schema: dict) -> dict:
    """
    Convert raw schema format { "columns": ["Table[Column]", ...] }
    into standard { "tables": [ { "name": ..., "columns": [{ "name": ...}] } ] }
    """
    try:
        # Extract columns from raw schema
        columns = raw_schema.get("columns", [])
        
        # Dictionary to group columns by table
        tables_dict = {}
        
        # Parse each column
        for column in columns:
            match = re.match(r'^([^\[]+)\[([^\]]+)\]$', column)
            if match:
                table_name = match.group(1)
                column_name = match.group(2)
                
                # Normalize casing (keep original, but also store lowercase if needed later)
                if table_name not in tables_dict:
                    tables_dict[table_name] = []
                
                tables_dict[table_name].append({"name": column_name})

        # Convert to final format
        tables = []
        for table_name, columns_list in tables_dict.items():
            tables.append({
                "name": table_name,
                "columns": columns_list
            })
        
        return {
            "tables": tables
        }

    except Exception as e:
        return {
            "tables": [],
            "error": str(e)
        }


def test_schema_conversion():
    """Test function to verify schema conversion works correctly"""
    # Test with your current schema format
    test_raw_schema = {
        "columns": [
            "SALESDATA[ROWID]",
            "SALESDATA[ORDERID]", 
            "SALESDATA[ORDERDATE]",
            "SALESDATA[SHIPDATE]",
            "SALESDATA[SHIPMODE]",
            "SALESDATA[CUSTOMERID]",
            "SALESDATA[CUSTOMERNAME]",
            "SALESDATA[SEGMENT]",
            "SALESDATA[COUNTRY]",
            "SALESDATA[CITY]",
            "SALESDATA[STATE]",
            "SALESDATA[POSTALCODE]",
            "SALESDATA[REGION]",
            "SALESDATA[PRODUCTID]",
            "SALESDATA[CATEGORY]",
            "SALESDATA[SUBCATEGORY]",
            "SALESDATA[PRODUCTNAME]",
            "SALESDATA[SALES]",
            "SALESDATA[QUANTITY]",
            "SALESDATA[DISCOUNT]",
            "SALESDATA[PROFIT]",
            "SALESDATA[OrderYear]"
        ],
        "rows": []
    }
    
    result = convert_raw_schema_to_standard_format(test_raw_schema)
    print("Converted schema:")
    import json
    print(json.dumps(result, indent=2))
    return result

if __name__ == "__main__":
    test_schema_conversion()




