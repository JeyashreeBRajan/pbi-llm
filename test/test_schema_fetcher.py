from app.schema_fetcher import fetch_semantic_model_schema, clean_schema

if __name__ == "__main__":
    raw_schema  = fetch_semantic_model_schema(
        "PBI_Automation_Testing", 
        "PBI_Sales_Performance_and_Customer_Review_Analysis"
    )
    schema = clean_schema(raw_schema)

    print("✅ Schema fetch completed!")