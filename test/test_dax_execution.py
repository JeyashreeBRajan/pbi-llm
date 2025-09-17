# test_dax_execution.py
import logging
from app.interactive_executor import fetch_dax_from_api, execute_dax_interactive

# -----------------------------
# Configure logging
# -----------------------------
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

def main():
    question = "Show me total sales by year"
    
    logging.info(f"🟢 Sending question to API: {question}")
    
    # Fetch DAX query from API
    try:
        dax_response = fetch_dax_from_api(question)
    except Exception as e:
        logging.error(f"❌ Failed to fetch DAX from API: {e}")
        return
    
    # Check if DAX was returned
    if "dax" in dax_response and dax_response["dax"].strip():
        dax_query = dax_response["dax"]
        logging.info(f"✅ Generated DAX:\n{dax_query}")
    
        # Execute DAX
        cols, rows = execute_dax_interactive(dax_query)
        logging.info(f"Columns: {cols}")
        logging.info(f"Preview of first 5 rows: {rows[:5]}")
    else:
        logging.error(f"❌ No DAX returned: {dax_response}")


if __name__ == "__main__":
    main()
