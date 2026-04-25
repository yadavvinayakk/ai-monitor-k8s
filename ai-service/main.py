from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import requests
import os

app = FastAPI()

LOKI_URL = os.getenv("LOKI_URL", "http://loki.monitoring.svc.cluster.local:3100")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

class LogAnalysisRequest(BaseModel):
    query: str = '{job="pod-logs"}'
    limit: int = 100

def fetch_logs_from_loki(query: str, limit: int):
    url = f"{LOKI_URL}/loki/api/v1/query_range"
    params = {"query": query, "limit": limit}
    try:
        response = requests.get(url, params=params, timeout=10)
        if response.status_code != 200:
            raise HTTPException(status_code=500, detail=f"Loki error: {response.text}")
        data = response.json()
        logs = []
        result = data.get("data", {}).get("result", [])
        for stream in result:
            for entry in stream.get("values", []):
                logs.append(entry[1])
        return logs
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def analyze_with_groq(logs: list):
    if not GROQ_API_KEY:
        return "GROQ_API_KEY missing"
    log_text = "\n".join(logs[:30])
    prompt = f"Analyze these logs and provide: 1. Errors 2. Root Cause 3. Solution.\nLogs:\n{log_text}"
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": prompt}]
    }
    try:
        resp = requests.post(url, json=payload, headers=headers)
        data = resp.json()
        if 'choices' in data:
            return data['choices'][0]['message']['content']
        return f"Groq API Error: {data}"
    except Exception as e:
        return f"Request Error: {str(e)}"

@app.post("/analyze")
def analyze(request: LogAnalysisRequest):
    logs = fetch_logs_from_loki(request.query, request.limit)
    if not logs: return {"message": "No logs found"}
    return {"analysis": analyze_with_groq(logs)}

@app.get("/health")
def health():
    return {"status": "healthy", "using": "Groq-Llama3"}
