import os
import requests
import json
import re
from typing import Optional, List
from dotenv import load_dotenv
from datetime import datetime

load_dotenv()

class GroqService:
    def __init__(self):
        self.api_key = os.getenv("GROQ_API_KEY")
        if not self.api_key:
            raise ValueError("GROQ_API_KEY not found in environment variables")
        
        self.api_url = "https://api.groq.com/openai/v1/chat/completions"
        self.model = os.getenv("GROQ_MODEL", "deepseek-r1-distill-llama-70b")

        # Ensure cache folder exists
        self.GROQ_CACHE_DIR = "groq_cache"
        os.makedirs(self.GROQ_CACHE_DIR, exist_ok=True)

    def save_groq_response(self, dataset: str, question: str, response_json: dict) -> str:
        """Save Groq raw response (or extracted DAX) to a JSON file for debugging"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_question = question.replace(" ", "_")[:50]
        filename = f"groq_{dataset}_{safe_question}_{timestamp}.json"
        file_path = os.path.join(self.GROQ_CACHE_DIR, filename)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(response_json, f, indent=2)
        return file_path

    def extract_dax(self, text: str) -> str:
        """
        Extract only the DAX query from LLM output.
        - Removes <think>...</think> blocks if present
        - Returns the query starting with EVALUATE
        """
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
        match = re.search(r"(EVALUATE[\s\S]+)", text, re.IGNORECASE)
        return match.group(1).strip() if match else text.strip()

    async def generate_dax(self,
                           question: str,
                           schema: dict,
                           suggestions: Optional[List[str]] = None,
                           return_raw: bool = False) -> str:
        """Generate DAX from question and schema using LLM"""
        schema_json = json.dumps(schema, indent=2)

        suggestion_text = ""
        if suggestions:
            suggestion_text = "\nClosest matching columns: " + ", ".join(suggestions)

        prompt_template = """
You are a DAX expert. Follow these rules STRICTLY:

1. Use only the tables and columns present in the attached JSON schema.
2. If the user mentions a column that doesn’t exist in the schema, automatically pick the closest matching column based on meaning.
   - For example: 'Revenue', 'Turnover' → 'Sales'; 'Patients' → 'PatientCount'; 'Admissions' → 'Visits'; 'Profit' → 'NetProfit'.
   - Always choose the most semantically appropriate column for any domain.
3. Always generate DAX starting with EVALUATE.
4. DO NOT include explanations, reasoning, or extra text — return only the DAX query.
5. Use table names and column names exactly as given in the schema.
6. Aggregate numeric columns using SUM unless otherwise specified.
7. Alias calculated or aggregated columns clearly (e.g., "Total Sales", "Year", "Total Patients").
8. When grouping by Year, Month, Quarter, or Date → use SUMMARIZECOLUMNS.
   - If these columns do not exist, derive them from date columns using YEAR(), MONTH(), QUARTER().
9. Prefer SUMMARIZECOLUMNS over GROUPBY unless absolutely necessary.
10. Return valid executable DAX only.

Applicable Domains:
- Finance & Stock: Sales Performance Dashboard, Profit & Loss Statement, Stock Market Dashboards
- Healthcare & Public Health: Patient Analytics, COVID-19 Active Cases Tracker, Pandemic Response Monitoring
- Manufacturing & Logistics: Production Monitoring, Inventory & Logistics
- Marketing & Campaigns: Campaign Effectiveness
- Education: Student & Faculty Insights
- Public & Government: Public Service Dashboards
- IT & Monitoring: Application Monitoring, Real-Time Event Dashboards, Network Performance Analytics

⚠️ Grouping Rules:
- When aggregating by Year, Month, or Quarter → ALWAYS use SUMMARIZECOLUMNS.
- If the schema does not contain a column like 'Year', 'Month', or 'Quarter', then use YEAR(), MONTH(), QUARTER() on the date column.
- NEVER use 'Column.[Year]' or similar hierarchy syntax unless that exact column exists in the schema.
- Do not use GROUPBY unless absolutely necessary. Prefer SUMMARIZECOLUMNS.

⚠️ Aggregation Rules:
- Aggregate numeric columns using SUM unless otherwise specified.
- Always alias calculated columns clearly (e.g., "Year", "Total Sales").
Example:

Schema: {example_schema}

User Question: Total sales by year
DAX Query:
EVALUATE
SUMMARIZECOLUMNS(
    YEAR('Sales'[OrderDate]),
    "Total Sales", SUM('Sales'[SalesAmount])
)

User Question: Total revenue by year
DAX Query:
EVALUATE
SUMMARIZECOLUMNS(
    YEAR('Sales'[OrderDate]),
    "Total Revenue", SUM('Sales'[SalesAmount])
)

User Question: Total patients admitted by month
DAX Query:
EVALUATE
SUMMARIZECOLUMNS(
    MONTH('Patients'[AdmissionDate]),
    "Total Patients", SUM('Patients'[PatientCount])
)

Now, for the actual question:

User Question: {question}
Schema: {schema_json}
DAX Query:
"""

        prompt = prompt_template.format(
            example_schema=json.dumps(
                {"tables": [{"name": "Sales", "columns": [{"name": "SalesAmount"}, {"name": "Year"}]}]},
                indent=2),
            question=question,
            schema_json=schema_json,
            suggestion_text=suggestion_text
        )

        raw_response = await self.get_response(prompt, dataset="dataset_unknown", question=question)

        if return_raw:
            return raw_response  # raw text

        dax_text = self.extract_dax(raw_response)
        self.save_groq_response("dataset_unknown", question, {"dax": dax_text})
        return dax_text

    async def get_response(self, prompt: str, dataset="dataset_unknown", question="question_unknown") -> str:
        """Call Groq API and return only the text output"""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
            "max_tokens": 1000
        }
        response = requests.post(self.api_url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]

# Create instance
try:
    groq_service = GroqService()
except Exception as e:
    print(f"Could not initialize Groq service: {e}")
    groq_service = None
