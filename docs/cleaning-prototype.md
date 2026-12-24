# Data-cleaning prototype

The workspace accepts a CSV up to 1 MB and 5,000 rows. It profiles column types, missing values, duplicate rows, and leading or trailing text whitespace. It returns a suggested plan only: no source data is changed or stored by this prototype.

## LLM intent translation

Without an LLM configuration, the application uses a conservative rule-based translator. It maps requests such as “remove duplicates” or “fill missing values” to the already detected, reviewable suggestions.

To enable an OpenAI-compatible chat-completions provider, add these server-only values to `.env` and restart the API:

```env
LLM_API_URL=https://your-provider.example/v1/chat/completions
LLM_API_KEY=your_provider_key
LLM_MODEL=your_model_name
```

The API key never reaches Vue. The LLM receives the user’s request and a compact profile (row count, column names/types, issue counts, and allowed suggestions). Raw CSV rows are not sent to the LLM. The model may only select from the existing suggestions, and every plan requires human review before a future apply step.
