# Intelitrade - Market News Analyzer MVP

This is a standalone prototype for Intelitrade, an AI-powered market terminal. This specific module tests the capability of an LLM to accurately ingest financial news text and output a structured quantitative "significance score" (1-10) using Pydantic and Google's Gemini 1.5 Flash model.

## Prerequisites

* Conda (Anaconda or Miniconda)
* A valid Google Gemini API Key

## Setup Instructions

**1. Clone or initialize the repository**

Ensure you are in the project root directory where your `intelitrade.yml` and `test_scorer.py` files are located.

**2. Build the Conda Environment**

We use an `environment.yml` file to handle all underlying C-library dependencies natively through Conda.
```bash
conda env create -f intelitrade.yml
```

**3. Activate the Environment**
```bash
conda activate intelitrade
```

**4. Configure Environment Variables**

Create a `.env` file in the root directory and add your Gemini API key:
```GEMINI_API_KEY=your_actual_api_key_here```

## Running the Test

With your `intelitrade` environment activated, execute the testing script:
```bash
python test_scorer.py
```
