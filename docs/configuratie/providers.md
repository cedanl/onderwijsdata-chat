# Providers & modellen

De app gebruikt [LiteLLM](https://docs.litellm.ai/docs/providers) als universele adapter. Dit betekent dat je met één instelling (`MODEL` in `.env`) kunt wisselen tussen veel taalmodellen zonder code te wijzigen. Het model moet tool-calling ondersteunen; niet elk voorbeeld hieronder is met deze app getest, dus test een nieuw model eerst.

Het `MODEL` veld volgt altijd het formaat `provider/model-naam`.

---

## Cloud providers

=== "Anthropic"
    ```dotenv
    MODEL=anthropic/claude-sonnet-4-6
    ANTHROPIC_API_KEY=sk-ant-...
    ```
    Andere modellen: `claude-opus-4-7`, `claude-haiku-4-5-20251001`

=== "OpenAI"
    ```dotenv
    MODEL=openai/gpt-4o
    OPENAI_API_KEY=sk-...
    ```

=== "Google Gemini"
    ```dotenv
    MODEL=gemini/<model-met-tool-calling>
    GEMINI_API_KEY=...
    # Kies een model uit de officiële modellijst van Google en test of tool calling met deze app werkt.
    # gemini-1.5-pro is door Google uitgeschakeld.
    ```

=== "Azure OpenAI"
    ```dotenv
    MODEL=azure/gpt-4o
    AZURE_API_KEY=...
    AZURE_API_BASE=https://<resource>.openai.azure.com
    AZURE_API_VERSION=2024-02-01
    ```

=== "Azure AI Foundry"
    Claude via Foundry:
    ```dotenv
    MODEL=azure_ai/claude-sonnet-5-5
    AZURE_AI_API_KEY=...
    AZURE_AI_API_BASE=https://<resource>.services.ai.azure.com/anthropic
    ```

    Open modellen (Llama, Mistral, Phi):
    ```dotenv
    MODEL=azure_ai/Llama-3.1-70B-Instruct
    AZURE_AI_API_KEY=...
    AZURE_AI_API_BASE=https://<endpoint>.services.ai.azure.com/models
    ```

    Meerdere Foundry-deployments in de model-picker:
    ```dotenv
    MODEL=azure_ai/claude-sonnet-5-5
    AZURE_AI_API_KEY=...
    AZURE_AI_API_BASE=https://<resource>.services.ai.azure.com/models
    AVAILABLE_MODELS=azure_ai/claude-sonnet-5-5,azure_ai/claude-opus-5-5
    ```

    !!! tip "Eén API key, meerdere modellen"
        Azure AI Foundry biedt meerdere model-deployments onder één endpoint. Gebruik `AVAILABLE_MODELS` om alle gewenste deployments in de picker te zetten — automatische detectie werkt hier niet omdat één API key meerdere modellen kan ontsluiten.

---

## Lokale modellen met Ollama

[Ollama](https://ollama.com) laat je open modellen lokaal draaien — geen cloud API key nodig, geen data die de organisatie verlaat.

### Installatie

Installeer Ollama en pull een model:

```bash
# Installeer Ollama (zie https://ollama.com/download)
ollama pull gpt-oss:20b        # aanbevolen, goede tool calling
ollama pull llama3.1:8b        # alternatief
ollama pull qwen2.5:14b        # alternatief
```

### Configuratie

```dotenv
MODEL=ollama_chat/gpt-oss:20b
OLLAMA_API_BASE=http://localhost:11434
```

In Docker (als Ollama op de host draait):

```dotenv
MODEL=ollama_chat/gpt-oss:20b
OLLAMA_API_BASE=http://host.docker.internal:11434
```

!!! warning "Gebruik `ollama_chat/` — niet `ollama/`"
    LiteLLM heeft twee prefixen voor Ollama. Alleen `ollama_chat/` ondersteunt `tools` en `tool_choice`. De app heeft tool calling nodig om data op te halen bij CBS, RIO en DUO — met `ollama/` werken de databronnen niet.

!!! note "Geen API key nodig"
    Ollama vereist geen API key. De app toont ook geen waarschuwing over ontbrekende keys wanneer `MODEL` begint met `ollama_chat/` of `ollama/`.

### Aanbevolen modellen

| Model | Grootte | Opmerkingen |
|-------|---------|-------------|
| `gpt-oss:20b` | ~12 GB | Sterk in tool calling, aanbevolen |
| `llama3.1:8b` | 5 GB | Goede balans snelheid/kwaliteit |
| `qwen2.5:14b` | 9 GB | Complexere analyses |
| `mistral` | 4 GB | Meertalig, goed Nederlands |

Controleer de [Ollama library](https://ollama.com/library) op de tag **Tools** om te zien welke modellen tool calling ondersteunen.

---

## SURF Willma AI-Hub

Willma biedt toegang tot open modellen voor het Nederlandse onderwijs via SURF.

```dotenv
MODEL=openai/<model-naam>
WILLMA_API_KEY=<jouw-willma-key>
WILLMA_BASE_URL=https://willma.surf.nl/api/v0
```

Zie [Configuratie](index.md#surf-willma-ai-hub) voor meer details.

Een verkenning van een on-demandmodel van Willma, met kosten, privacypunten en een meetplan: [Nemotron via Willma](../willma-nemotron-verkenning.md).

---

## Hoe LiteLLM providers koppelt

LiteLLM leest omgevingsvariabelen automatisch per provider:

| Provider | Omgevingsvariabele |
|----------|--------------------|
| Anthropic | `ANTHROPIC_API_KEY` |
| OpenAI | `OPENAI_API_KEY` |
| Azure OpenAI | `AZURE_API_KEY`, `AZURE_API_BASE`, `AZURE_API_VERSION` |
| Azure AI Foundry | `AZURE_AI_API_KEY`, `AZURE_AI_API_BASE` |
| Gemini | `GEMINI_API_KEY` |
| Ollama | `OLLAMA_API_BASE` (bijv. `http://localhost:11434`, zonder `/v1`) |
| SURF Willma | `WILLMA_API_KEY`, `WILLMA_BASE_URL` |

Je hoeft dus alleen de variabelen in te stellen die bij jouw gekozen provider horen — de rest kan leeg blijven. Alle providers zijn ook gedocumenteerd in [`.env.example`](https://github.com/cedanl/onderwijsdata-chat/blob/main/.env.example).
