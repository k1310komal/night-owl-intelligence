# 🌙 Zippto Night Owl – AI-Powered Business Analytics Platform

**Turning midnight delivery data into smarter business decisions.**

An end-to-end business analytics platform designed to evaluate the performance and profitability of Zippto's midnight grocery delivery operations (12 AM–4 AM).

Combining data analytics, statistical experimentation, machine learning, interactive dashboards, and Generative AI to uncover business insights, understand customer behaviour, optimize operational costs, and support data-driven decisions.

**📊 Business Analytics | 📈 Experimentation | 🤖 Hybrid RAG | 🔮 Demand Forecasting**

---

## 🚀 Live Demo

- **Live Application:** [Zippto Night Owl](https://night-owl-intelligence.up.railway.app/)
- **GitHub Repository:** [night-owl-intelligence](https://github.com/k1310komal/night-owl-intelligence)

## 🎯 Business Problem

Zippto launched a midnight grocery delivery service across four cities, operating between 12 AM and 4 AM.

The business needs to understand:

- Is midnight delivery actually profitable?
- Which cities generate the highest losses?
- Does free delivery encourage customers to order more?
- Are customers developing repeat night-order habits?
- How do rider and operating costs affect profitability?
- What will future night-time demand look like?

This project investigates these questions using dataset-driven calculations, statistical methods, forecasting, and AI-powered business insights.

## ✨ Key Features

### 📊 1. Interactive Business Dashboard

- Executive overview with important business KPIs.
- City-wise and time-wise performance.
- Night vs day order comparisons.
- Revenue and profitability analysis.
- Customer segmentation and repeat-order behaviour.
- Interactive filters and visualizations.

### 💰 2. Unit Economics & Profitability

- Net GMV and revenue analysis.
- Rider, packaging, and store operating costs.
- Contribution margin and margin per order.
- City-wise and hourly profitability.
- Rider cost increase scenarios (+10%, +15%, +20%).

### 🧪 3. A/B Experiment Analysis

- Treatment vs control comparison.
- Free delivery impact on night orders.
- Orders per assigned user.
- Statistical significance and confidence intervals.
- Customer behaviour and business impact.

### 👥 4. Customer Analytics

- Night-only and day-only customers.
- Customers ordering during both periods.
- Repeat purchase analysis.
- Customer order frequency.
- Customer behaviour insights.

### 🔮 5. Demand Forecasting

- Four-week night demand forecast.
- Historical vs predicted demand.
- Forecast evaluation metrics.
- City-wise forecasts where supported by the data.

### 🤖 6. AI Business Assistant

Ask business questions in natural language and receive data-grounded answers.

- Hybrid RAG using FAISS and BM25.
- Semantic search and keyword retrieval.
- Read-only natural-language-to-SQL with safety validation.
- DuckDB-powered numerical answers.
- Conversational memory and follow-up questions.
- Answers to all 12 mandatory business questions.
- Bonus and open-ended dataset questions.
- Source and calculation transparency.
- Local LLM execution using Ollama and Llama 3.2.

### 📄 7. Automated Business Reports

- Executive summary reports.
- Detailed business analytics reports.
- CFO-ready business insights.
- PDF report generation.
- Data-backed recommendations.

## 🛠️ Technology Stack

| Category                 | Technologies                                                                            |
| ------------------------ | --------------------------------------------------------------------------------------- |
| **Languages**            | Python, TypeScript, SQL                                                                 |
| **Data & Analytics**     | Pandas, NumPy, SciPy, Statsmodels, Scikit-learn                                         |
| **Databases**            | DuckDB, SQLite                                                                          |
| **Dashboard**            | Streamlit, Plotly                                                                       |
| **Web App Frontend**     | React, Vite, Tailwind CSS, Recharts                                                     |
| **Web App Backend**      | Node.js, Express, tsx                                                                   |
| **AI / Retrieval**       | Hybrid RAG, FAISS, BM25, Embeddings, Ollama, Read-only NL-to-SQL with safety validation |
| **Testing & Deployment** | unittest, Git, GitHub, Railway                                                          |

## 🏗️ Project Architecture

```text
                 BUSINESS DATA
                       |
                       v
             DATA CLEANING & VALIDATION
                       |
                       v
                DUCKDB DATABASE
                       |
                       v
              BUSINESS ANALYTICS
                       |
          +------------+------------+
          |            |            |
          v            v            v
      Customer     Experiment    Profitability
      Analytics    Analysis      Analysis
          |            |            |
          +------------+------------+
                       |
                       v
              DEMAND FORECASTING
                       |
             +---------+---------+
             |                   |
             v                   v
       STREAMLIT DASHBOARD    HYBRID RAG
                                  |
                            FAISS + BM25
                                  |
                           BUSINESS CONTEXT
                                  |
                           READ-ONLY NL-to-SQL
                                  |
                                  v
                         AI BUSINESS ASSISTANT
```

## 📌 Mandatory Business Questions

The platform addresses 12 key business questions:

1. How many delivered orders remain after cleaning across all 16 weeks?
2. What is the city-wise net GMV since launch?
3. What percentage of orders occur at night?
4. How do night and day AOV and GMV compare?
5. What is the night vs day on-time delivery rate?
6. How does contribution margin per order compare between night and day?
7. Which city has the most negative night contribution margin per order?
8. What is the night repeat customer rate?
9. How does the refund rate compare between night and day?
10. How many duplicate order rows were removed?
11. How many raw records contain UTC timestamps?
12. Does free delivery increase night orders per assigned user?

The AI assistant also supports bonus questions and open-ended natural-language questions using the actual dataset schema and verified calculations.

## 🧠 AI Business Assistant – How It Works

### Hybrid Retrieval (RAG)

- **FAISS:** Semantic similarity search.
- **BM25:** Keyword-based retrieval.
- **Embeddings:** Represent business documentation for semantic retrieval.
- **Reciprocal Rank Fusion:** Combines results from semantic and keyword retrieval.

### Data Querying

- Understands natural-language business questions.
- Uses read-only SQL with safety validation.
- Queries DuckDB for numerical calculations.
- Reuses verified analytics modules for statistical and forecasting questions.
- Explains results using retrieved business context and calculated values.

The LLM explains results, while numerical answers come from database queries and verified calculations—not invented by the language model.

## ⚙️ Run Locally

### 1. Clone the repository

```bash
git clone https://github.com/k1310komal/night-owl-intelligence.git
cd night-owl-intelligence
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

Activate on Windows:

```powershell
.\venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure the local AI model

Install [Ollama](https://ollama.com/) and pull the configured model:

```bash
ollama pull llama3.2:3b
```

Make sure Ollama is running and the model is available locally.

### 5. Run the application

```bash
streamlit run app.py
```

## 🚂 Deployment – Railway

The application is deployed using **Railway** and connected to the GitHub repository.

**Live URL:** [https://night-owl-intelligence.up.railway.app/](https://night-owl-intelligence.up.railway.app/)

Deployment workflow:

1. Push the latest project changes to GitHub.
2. Connect the GitHub repository to Railway.
3. Configure the application service and required environment variables.
4. Set the appropriate build and start commands.
5. Deploy the application.
6. Verify the public Railway URL.

### Deployment Notes

- Store API keys and credentials in Railway environment variables.
- Never commit secrets to GitHub.
- Ensure the application listens on the port provided by Railway through the `PORT` environment variable.
- Verify that required datasets, database files, and runtime assets are available.
- Local Ollama execution is not automatically available on Railway. Configure a reachable model service or supported hosted LLM provider if the deployed chatbot requires an LLM.

## 📊 Business Value

This platform helps management:

- Evaluate whether midnight delivery is financially sustainable.
- Identify profitable and loss-making cities.
- Understand customer ordering patterns.
- Measure the impact of free delivery.
- Explore operational cost scenarios.
- Anticipate future demand.
- Make evidence-based business decisions.

## 🔍 Important Methodology

- Night operations are defined as 12 AM to 4 AM IST.
- Night service launch date: 28 September 2026.
- Applicable operational metrics use cleaned delivered orders.
- Experiment analysis retains zero-order assigned users in the denominator.
- Store-night operating costs are included even when a store has zero orders.
- Numerical AI answers are grounded in database queries and verified analytics.
- Actual historical results are distinguished from hypothetical business scenarios.
- Missing or unsupported data is identified rather than replaced with assumptions.

## 🔮 Future Improvements

- More advanced forecasting models.
- Additional LLM provider integrations, if required.
- Automated business alerts.
- Real-time data pipeline integration.
- Enhanced operational recommendations.

## 👩‍💻 Author

**Komal Suresh**
BE Computer Science and Engineering

Interested in Data Analytics, Artificial Intelligence, and Software Development.

---

**🌙 From midnight data to meaningful business decisions.**

*Built with Python, SQL, Analytics & AI.*
