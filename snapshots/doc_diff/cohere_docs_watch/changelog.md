> This page is for version v2 API (default).
> For other versions, use one of these documentation indexes:
> - v2 API (default): https://docs.cohere.com/v2/llms.txt
> - v1 API: https://docs.cohere.com/v1/llms.txt

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.cohere.com/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.cohere.com/_mcp/server.

# Release Notes

## Announcing Cohere Parse 5.1

> Announcement for Parse 5.1, an upgrade to Cohere's document parsing model with higher accuracy, 80 languages, and higher throughput.

We're pleased to announce the release of [Parse 5.1](/v2/docs/parse), the latest version of Cohere's document
parsing model. Parse 5.1 is a drop-in upgrade to Parse 5.0: it reads page images, from contracts and filings
to scans and smartphone photos, and turns them into clean Markdown for search, RAG, and AI agents.

## What's new

* **Higher accuracy**: Parse 5.1 averages 78.5 across 12 document parsing benchmarks, more than nine points
  higher than Parse 5.0, and is the highest-scoring dedicated document parser we evaluated.
* **80 supported languages**: Coverage expands from 9 to 80 languages across Latin, CJK, Cyrillic, Indic,
  Arabic, Hebrew, and other scripts. Newly supported languages include Chinese, Hindi, Russian, Dutch, Polish,
  Turkish, Indonesian, Vietnamese, Hebrew, Persian, Thai, and Greek.
* **Better results on challenging documents**: Improved parsing of tables, scans, and photographed pages.
* **Higher throughput**: Parse 5.1 processes 8.7 pages per second on a single NVIDIA H100 GPU, nearly four
  times as many as Parse 5.0.
* **Lower price**: Parse 5.1 costs \$1.00 per 1,000 pages on the Cohere API, down from \$1.50.

## Technical details

|                    | Parse 5.1                                                       |
| ------------------ | --------------------------------------------------------------- |
| **Model name**     | `parse-v5.1`                                                    |
| **Parameters**     | 2.3B                                                            |
| **Context length** | 8192                                                            |
| **Input**          | Images (Base64-encoded data URI or image URL)                   |
| **Output**         | Markdown, with bounding boxes for visual elements               |
| **Languages**      | 80 (see [supported languages](/v2/docs/parse#supported-languages)) |
| **API endpoint**   | [Parse](/v2/reference/parse)                                    |

## Upgrading

Parse 5.1 doesn't change API inputs or outputs. To upgrade, change the `model` parameter to `parse-v5.1`:

**`cURL`**

```bash cURL
curl --request POST \
  --url https://api.cohere.com/v2/parse \
  --header 'accept: application/json' \
  --header 'content-type: application/json' \
  --header "Authorization: bearer $CO_API_KEY" \
  --data '{
    "model": "parse-v5.1",
    "document": {
      "type": "image_url",
      "image_url": "https://cohere.com/favicon-32x32.png"
    },
    "output_format": "markdown"
  }'
```

Requests to `parse-v5.0` continue to work with a deprecation notice until Parse 5.0 is deprecated on February
15, 2027. If you run Parse in a private deployment, move to the Parse 5.1 container, as Parse 5.0 containers
no longer receive updates. See [Deprecations](/v2/docs/deprecations) for details.

## Availability

* **Cohere API**: \$1.00 per 1,000 pages, subject to [rate limits](/v2/docs/rate-limits). You can also try Parse
  5.1 for free with a trial API key.
* **Model Vault**: For production workloads, deploy Parse 5.1 in a dedicated [Model Vault](/v2/docs/model-vault).
  New Model Vault deployments use Parse 5.1.
* **Microsoft Foundry**: [Cohere-parse-v5.1](https://ai.azure.com/catalog/models/Cohere-parse-v5.1)
* **Amazon SageMaker**: [Cohere Parse 5.1](https://aws.amazon.com/marketplace/pp/prodview-p2s2msosy74ag)
* **Private deployments** in your own VPC or on-premises:
  [contact our team](https://cohere.com/contact-sales).

For more details, see the [Parse model documentation](/v2/docs/parse) and the
[launch blog post](https://cohere.com/blog/parse-5-1).

## Announcing Cohere Transcribe 2 and Transcribe 2 Nano

> Announcement for Cohere Transcribe 2 and Transcribe 2 Nano, open-weight speech recognition models with word-level timestamps and automatic language detection.

We're pleased to announce the release of [Cohere Transcribe 2 and Transcribe 2 Nano](/v2/docs/transcribe), two
open-weight automatic speech recognition (ASR) models that set a new standard for transcription accuracy and
throughput.

* **Transcribe 2** has the lowest word error rate (WER) of any open-weight model we tested across English and
  multilingual benchmarks, including far-field audio, long-form recordings, accented English, and code-switching.
* **Transcribe 2 Nano** is a quarter of the size of the original Cohere Transcribe (`cohere-transcribe-03-2026`), with lower English WER, making it a
  strong fit for laptops, phones, edge devices, and high-volume workloads.

## What's new

* **Better accuracy at the same size**: Transcribe 2 has 30% fewer English errors than Cohere Transcribe (`cohere-transcribe-03-2026`), with
  gains across all 14 supported languages.
* **Word-level timestamps**: Both models return the start and end time of each word, with no separate aligner.
* **Automatic language detection**: Set `language` to `auto` and the model identifies the spoken language from the audio.
* **Verbatim or clean transcripts**: Use `transcript_mode` to choose between an as-spoken transcript and a clean one
  that removes disfluencies such as filler words and repetitions.
* **Higher throughput**: A new, more efficient architecture lets Transcribe 2 run at more than 8,700× real time and
  Transcribe 2 Nano at more than 20,000× real time.

## Technical details

|                  | Transcribe 2                                                                                                                          | Transcribe 2 Nano                                             |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| **Model name**   | `cohere-transcribe-2.0`                                                                                                               | `cohere-transcribe-2.0-nano`                                  |
| **Parameters**   | 2B                                                                                                                                    | 450M                                                          |
| **Input**        | Audio waveform                                                                                                                        | Audio waveform                                                |
| **Output**       | Text, with optional word-level timestamps                                                                                             | Text, with optional word-level timestamps                     |
| **Languages**    | English, French, German, Italian, Spanish, Portuguese, Greek, Dutch, Polish, Chinese (Mandarin), Japanese, Korean, Vietnamese, Arabic | Same 14 languages                                             |
| **License**      | [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0)                                                                             | [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0)     |
| **API endpoint** | [Audio Transcriptions](/v2/reference/create-audio-transcription)                                                                         | [Audio Transcriptions](/v2/reference/create-audio-transcription) |

## Getting started

Both models are available through the [Audio Transcriptions API](/v2/reference/create-audio-transcription). The following
request transcribes an audio file, detects its language automatically, and returns word-level timestamps:

**`cURL`**

```bash cURL
curl --request POST \
  --url https://api.cohere.com/v2/audio/transcriptions \
  --header "Authorization: Bearer $CO_API_KEY" \
  --form model=cohere-transcribe-2.0 \
  --form language=auto \
  --form response_format=verbose_json \
  --form "timestamp_granularities[]=word" \
  --form file=@./sample.wav
```

To upgrade from Cohere Transcribe (`cohere-transcribe-03-2026`), change the `model` parameter to `cohere-transcribe-2.0` or
`cohere-transcribe-2.0-nano`. Existing requests keep working without other changes. See the
[Audio Transcription quickstart](/v2/docs/audio-transcription-quickstart) to get started.

If you transcribe Arabic audio, Transcribe 2 and Transcribe 2 Nano both outperform
[Cohere Transcribe Arabic](/v2/docs/transcribe#cohere-transcribe-arabic) on the Open Universal Arabic ASR Leaderboard, so you no longer need
a dedicated model for Arabic.

## Availability

* **Cohere API**: Free, rate-limited access for experimentation. See
  [Different Types of API Keys and Rate Limits](/v2/docs/rate-limits).
* **OpenRouter**: Pay-as-you-go access with per-minute pricing is coming soon.
* **Model Vault**: For production workloads without rate limits, deploy either model in a dedicated
  [Standard Vault](/v2/docs/model-vault/standard/supported-models), on one NVIDIA H100 80GB GPU per replica.
  [Contact our team](https://cohere.com/contact-sales) to discuss your requirements.
* **Open weights**: Download the weights from Hugging Face:
  [Transcribe 2](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) and
  [Transcribe 2 Nano](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano). Both models run with Hugging Face
  Transformers and vLLM. To try them without any setup, use the [Hugging Face Space](https://huggingface.co/spaces/CohereLabs/cohere-transcribe-2.0).

For more details, see the [Cohere Transcribe model documentation](/v2/docs/transcribe), the
[launch blog post](https://cohere.com/blog/transcribe-2), and the [technical report](https://cohere.com/research/papers/cohere-transcribe-2-0-robust-speech-recognition-with-timestamps-2026-12-07).

## Embed 5 and Rerank 5 Are Now Available on OpenRouter

> Cohere's Embed 5 and Rerank 5 models, in Pro and Fast variants, are now available on OpenRouter through its Embeddings and Rerank APIs.

Cohere's [Embed 5](/v2/docs/cohere-embed) and [Rerank 5](/v2/docs/rerank) models are now available on
[OpenRouter](https://openrouter.ai/cohere). If you build on OpenRouter, you can now add Cohere embeddings and reranking
to your search and RAG pipelines with your existing OpenRouter API key.

## Available models

* [Embed 5 Pro](https://openrouter.ai/cohere/embed-5-pro) (`cohere/embed-5-pro`): Optimized for the highest retrieval
  quality, particularly for offline indexing and quality-critical retrieval.
* [Embed 5 Fast](https://openrouter.ai/cohere/embed-5-fast) (`cohere/embed-5-fast`): Optimized for low latency and high
  throughput, particularly for interactive search, agent loops, and high-volume query traffic.
* [Rerank 5 Pro](https://openrouter.ai/cohere/rerank-5-pro) (`cohere/rerank-5-pro`): Optimized for the highest ranking
  quality, particularly for complex, reasoning-heavy queries and long or domain-specific documents.
* [Rerank 5 Fast](https://openrouter.ai/cohere/rerank-5-fast) (`cohere/rerank-5-fast`): Rerank 5 quality for latency-
  and cost-sensitive workloads. Outperforms Rerank 4 Pro.

Embed 5 accepts text, images, and mixed text-and-image inputs such as PDF pages. Embed 5 Pro and Fast share an
embedding space, so you can index your corpus with Pro and embed queries with Fast.

For pricing, see each model's OpenRouter page.

## Getting started

See [Using Cohere Models on OpenRouter](/v2/docs/cohere-on-openrouter) for the full list of Cohere models on OpenRouter, a
setup checklist, and the differences from the Cohere API. For an end-to-end retrieval pipeline, see OpenRouter's
[RAG with Embeddings & Rerank](https://openrouter.ai/docs/cookbook/evaluate-and-optimize/rag) cookbook.

For more on the models themselves, see the [Embed 5 announcement](/v2/changelog/embed-v5) and the
[Rerank 5 announcement](/v2/changelog/rerank-v5).

## Open Models and Regional Serving in Model Vault

> Model Vault now runs leading open models alongside Cohere's models, with Zero Data Retention by default and serving in the US, EU, and Canada.

[Model Vault](/v2/docs/model-vault) and [Model Vault Encrypted](/v2/docs/model-vault/encrypted) now run
leading third-party open models alongside Cohere's models, on fully managed, dedicated
infrastructure. You can choose the right model for each task and run every one of them with the same
protections.

## Key features

* **Open models in Model Vault**: deploy models from DeepSeek, Z.ai (GLM), Xiaomi (MiMo), NVIDIA (Nemotron), Google (Gemma), OpenAI (GPT-OSS), Microsoft (Phi), Alibaba (Qwen), and Mistral AI. See [Standard Vault supported models](/v2/docs/model-vault/standard/supported-models).
* **Open models in Model Vault Encrypted**: run Gemma, GPT-OSS, Phi, Qwen, Devstral, and Ministral with confidential computing, so not even Cohere or the cloud provider can see your prompts or responses. See [Encrypted Vault supported models](/v2/docs/model-vault/encrypted/supported-models).
* **Zero Data Retention by default**: prompts and responses are not retained in Model Vault.
* **Regional serving**: Model Vault runs in the United States, the European Union, and Canada. Model Vault Encrypted runs in the United States, with the European Union and Canada coming soon. See [Regions](/v2/docs/model-vault/regions).

## Calling open models

Open models are served through the OpenAI-compatible Chat Completions API at your vault endpoint:

**`PYTHON`**

```python PYTHON
from openai import OpenAI

client = OpenAI(
    api_key="<COHERE_API_KEY>",
    base_url="<YOUR_VAULT_ENDPOINT_URL>/v1",
)

response = client.chat.completions.create(
    model="deepseek-v4-1-flash",
    messages=[{"role": "user", "content": "Hello from Model Vault!"}],
)

print(response.choices[0].message.content)
```

See [Calling a Standard Vault over the API](/v2/docs/model-vault/standard/api-access#calling-open-models)
and [Calling an Encrypted Vault over the API](/v2/docs/model-vault/encrypted/api-usage#calling-open-models).

## Availability

Open models are available today in the [Model Vault app](https://vault.cohere.com/). Model Vault is
priced per GPU, per hour, for both Standard and Encrypted Vaults; see the
[pricing page](https://cohere.com/pricing). For reserved capacity,
[contact our sales team](https://cohere.com/contact-sales).

## Announcing Cohere's Rerank 5 Models

> Announcement for Rerank 5 Pro and Fast, Cohere's most advanced reranking models for enterprise retrieval, with Context Focus and calibrated relevance scores.

We're pleased to announce the release of [Rerank 5](/v2/docs/rerank), Cohere's most advanced reranking models for enterprise retrieval: sharper search, with fewer tokens sent to your LLM.

Rerank 5 Pro delivers our highest reranking quality yet, with its largest gains on reasoning-intensive retrieval and in enterprise domains such as finance, healthcare, and scientific research. Rerank 5 Fast brings that quality to latency- and cost-sensitive workloads, and outperforms our previous-generation Rerank 4 Pro model.

## Key features

* **Two model variants available:**
  * `rerank-v5.0-pro`: Optimized for the highest ranking quality, particularly for complex, reasoning-heavy queries and long or domain-specific documents.
  * `rerank-v5.0-fast`: Optimized for low latency and high throughput, particularly for high-volume search and agents that run many searches per task.
* **Context Focus**: An optional capability that returns the most relevant passages within each document, as scored character spans, in the same Rerank call. Pass only those passages to your LLM to cut token costs, or highlight them to show users why a result matched.
* **Calibrated relevance scores**: Scores are consistent across queries and domains, so you can set one threshold to decide which results reach your LLM.
* **Multilingual support**: Supports over 100 languages.
* **Extended context length**: 32k token context window.
* **Semi-structured data support**: Rerank JSON, tables, and other records formatted as YAML strings.

## Upgrading

Rerank reads raw text at query time, so upgrading doesn't require re-indexing or re-embedding your corpus. To upgrade from an earlier Rerank model, update the `model` parameter to `rerank-v5.0-pro` or `rerank-v5.0-fast`. Context Focus is off by default.

## Example query with Context Focus

**`cURL`**

```bash cURL
curl --request POST \
  --url https://api.cohere.com/v2/rerank \
  --header 'accept: application/json' \
  --header 'content-type: application/json' \
  --header "Authorization: bearer $CO_API_KEY" \
  --data '{
    "model": "rerank-v5.0-pro",
    "query": "What is the capital of the United States?",
    "top_n": 3,
    "documents": [
      "Carson City is the capital city of the American state of Nevada.",
      "The Commonwealth of the Northern Mariana Islands is a group of islands in the Pacific Ocean. Its capital is Saipan.",
      "Washington, D.C. (also known as simply Washington or D.C., and officially as the District of Columbia) is the capital of the United States. It is a federal district.",
      "Capitalization or capitalisation in English grammar is the use of a capital letter at the start of a word. English usage varies from capitalization in other languages.",
      "Capital punishment has existed in the United States since before the United States was a country. As of 2017, capital punishment is legal in 30 of the 50 states."
    ],
    "relevant_spans": {
      "mode": "enabled",
      "threshold": 0.3,
      "max_spans": 10
    }
  }'
```

Each result includes its `relevance_score` and, where passages meet the `threshold`, a `relevant_spans` list with the `start` and `end` character offsets of each passage in the original document and its `score`.

## Availability

Rerank 5 is available through the [Rerank API](/v2/reference/rerank), as well as Microsoft Foundry
([Pro](https://ai.azure.com/catalog/models/Cohere-rerank-v5-pro),
[Fast](https://ai.azure.com/catalog/models/Cohere-rerank-v5-fast)) and Amazon SageMaker
([Pro](https://aws.amazon.com/marketplace/pp/prodview-6hcingojlkj32),
[Fast](https://aws.amazon.com/marketplace/pp/prodview-uu644hmeoibm2)).
For deployment on dedicated infrastructure, Rerank 5 is also available in Cohere's [Model Vault](/v2/docs/model-vault)
(see [Model Vault pricing](https://cohere.com/pricing)). For private deployments in your own VPC or on-premises,
[contact our sales team](https://cohere.com/contact-sales).

For more details, see the [model documentation](/v2/docs/rerank), the [Rerank overview](/v2/docs/rerank-overview),
and the [best practices guide](/v2/docs/reranking-best-practices).

## Announcing Cohere's Embed 5 Models

> Release announcement for Embed 5 Pro and Embed 5 Fast, Cohere's most powerful family of embeddings models for enterprise search and retrieval.

We're pleased to announce the release of [Embed 5](/v2/docs/cohere-embed), Cohere's most powerful embeddings family yet.

Embed 5 delivers frontier retrieval quality on complex enterprise data, with major gains over Embed 4 on visually rich documents, financial filings, parsed PDFs, code, and multilingual retrieval.

## Key features

* **Two model variants available:**
  * `embed-v5.0-pro`: Optimized for the highest retrieval quality, particularly for offline indexing and quality-critical retrieval
  * `embed-v5.0-fast`: Optimized for low latency and high throughput, particularly for interactive search, agent loops, and high-volume query traffic
* **Shared embedding space**: Pro and Fast share an embedding space, so a corpus indexed with one model can be queried with the other. We recommend indexing with Pro and querying with Fast.
* **Multimodal inputs**: Embed text, images, and mixed text-and-image inputs (e.g. PDF pages) in a single vector
* **Multilingual support**: Supports over 100 languages
* **Extended context length**: 128k token context window
* **Flexible storage**: Matryoshka embeddings in the following dimensions: `[256, 512, 768, 1024, 1536, 2048]`, with `float`, `int8`, and `binary` output types

## Availability

Embed 5 is available through the [Embed API](/v2/reference/embed), as well as Microsoft Foundry
([Pro](https://ai.azure.com/catalog/models/Cohere-Embed-V5-Pro),
[Fast](https://ai.azure.com/catalog/models/Cohere-Embed-V5-Fast)) and Amazon SageMaker
([Pro](https://aws.amazon.com/marketplace/pp/prodview-pobc74bcuaohi),
[Fast](https://aws.amazon.com/marketplace/pp/prodview-qffayhd7sgkja)).
For deployment on dedicated infrastructure, Embed 5 is also available in Cohere's [Model Vault](/v2/docs/model-vault).

For more details, see the [model documentation](/v2/docs/cohere-embed).

## Announcing Cohere's North Small Translate

> This announcement covers the release of North Small Translate, Cohere's open-weights machine translation model.

We're pleased to announce the release of
[North Small Translate](/v2/docs/north-small-translate-1.0), an open-weights mixture-of-experts model purpose-built
for machine translation across more than 50 languages.

North Small Translate is designed to give researchers, developers, and enterprises flexible ways to evaluate and
deploy machine translation while retaining control over their data and infrastructure.

## Key features

* **Purpose-built translation**: Optimized for machine translation across more than 50 languages and locale
  variants.
* **Efficient MoE architecture**: 218 billion total parameters with 25 billion active parameters.
* **Flexible deployment**: Available through the free-tier Chat V2 API and as open weights in W4A16, FP8, and BF16
  for non-commercial use.
* **Private deployment**: Suggested deployment hardware by quantization format:
  * **W4A16**: Two H100s or one B200
  * **FP8**: Four H100s or two B200s
  * **BF16**: Eight H100s or four B200s

## Technical details

* **Model name**: `north-small-translate-1.0`
* **Context length**: 16K
* **License**:
  [Creative Commons Attribution-NonCommercial 4.0](https://creativecommons.org/licenses/by-nc/4.0/)
* **Open-weights formats**: W4A16, FP8, and BF16

## Availability

North Small Translate is available on the free tier through the [Chat V2 API](/v2/reference/chat). Open weights are
available in W4A16, FP8, and BF16 on [Hugging Face](https://huggingface.co/CohereLabs/North-Small-Translate-1.0)
for non-commercial use under the CC BY-NC 4.0 license.

For supported languages, use cases, and an API example, see the
[model documentation](/v2/docs/north-small-translate-1.0).

## Meet Cohere Parse

> This announcement covers the release of Cohere Parse, Cohere's document parsing model for visual understanding and document intelligence workflows.

Today we are releasing Cohere [Parse](/v2/docs/parse).

Parse (model ID: `parse-v5.0`) turns complex documents into clean, structured Markdown ready for downstream AI workflows. The 2.3B-parameter multimodal model extracts text in reading order, tables, lists, forms, images and captions, page boundaries, and visual element locations.

Outputs include Markdown/HTML content, HTML-formatted tables, bounding boxes, and image descriptions — preserving both document structure and layout for easier rendering and processing.

Key specs: 8K context window · \~4.6GB model size · Markdown output

## Availability

Cohere Parse is available through the Parse API, as well as [Microsoft Foundry](https://ai.azure.com/catalog/models/Cohere-parse-v5) and [AWS SageMaker](https://aws.amazon.com/marketplace/pp/prodview-25vdn5x53zqgo).
For deployment on dedicated infrastructure, Parse is also available in [Model Vault](/v2/docs/model-vault).

For more details, see the [model documentation](/v2/docs/parse).

## Meet Cohere Transcribe Arabic

> This announcement covers the release of Cohere Transcribe Arabic, Cohere's specialist speech recognition model for transcribing Arabic audio.

Today we are releasing [Cohere Transcribe Arabic](/docs/transcribe-arabic).

This open-source speech-to-text model is a fine-tune of Cohere Transcribe using Arabic speech data. It
lets Arabic speakers transcribe their voice with unmatched accuracy and support for regional dialects or
speech patterns.

It is currently the most accurate open-source Arabic ASR model available today and is optimized for
production inference and throughput.

## Technical Details

* **Model Name**: `cohere-transcribe-arabic-07-2026`
* **Size**: 2B
* **Architecture**: conformer-based encoder-decoder
* **Languages supported**: Arabic (all major dialects), English (including English spoken with an
  Arabic accent)
* **License**: [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0)

## Availability

Cohere Transcribe Arabic is available through the V2 Audio Transcriptions API and as open weights on
[Hugging Face](https://huggingface.co/CohereLabs/cohere-transcribe-arabic-06-2026). For
production use, [Model Vault](/v2/docs/model-vault) deployment is also supported.

For more details, see the [model documentation](/docs/transcribe-arabic).

## Announcing Cohere's North Mini Code

> This announcement covers the release of North Mini Code, Cohere's first open-source agentic coding model.

We're pleased to announce the release of [North Mini Code](/v2/docs/north-mini-code-1.0), Cohere's first
agentic coding model. It is a 30 billion total / 3 billion active parameter Mixture of Experts model
trained specifically for agentic coding, with a small enough active footprint to run on local hardware.

## Technical Details

* **Model Name**: `north-mini-code-1.0`
* **Context Length**: 256K input, 64K output
* **License**: [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0)

## Availability

North Mini Code is available through the Chat V2 API and as open weights on Hugging Face. For
production use, [Model Vault](/v2/docs/model-vault) deployment is also supported.

For more details, see the [model documentation](/v2/docs/north-mini-code-1.0).

## Announcing Cohere's Command A+

> This announcement covers the release of Command A+, Cohere's last model in the Command A family.

We're pleased to announce the release of [Command A+](/v2/docs/command-a-plus), the last model in the Command A
family of models, combining support for vision inputs, reasoning capabilities, translation capabilities, and
agentic tasks all within the same model. It is also notably our first Mixture of Experts (MoE) model with 25
billion active parameters ands 218 billion total parameters.

## Key Features

* **Agentic Applications**: With notable performance increases in tool use and agentic tasks, Command A+ is
  the strongest agentic model in the Command family.
* **Expanded Multilingual Support**: With 48 languages supported, including all official EU languages, this
  more than doubles the support of languages from our prior models.
* **Efficient & Fast**: With as few as 1 x B200 or 2 x H100s required to deploy the model, and up to 110%
  throughput increase and 30% decrease in latency over Command A Reasoning, the model is designed for
  production-grade deployments.

## Technical Details

* **Model Name**: command-a-plus-05-2026
* **Context Length**: 128K input, 64K output
* **Languages covered**: English, Arabic, Bulgarian, Bengali, Catalan, Czech, Danish, German, Greek, Spanish, Estonian, Persian, Finnish, Filipino, French, Irish, Hebrew, Hindi, Croatian, Hungarian, Indonesian, Icelandic, Italian, Japanese, Korean, Lithuanian, Latvian, Malay, Maltese, Dutch, Norwegian, Punjabi, Polish, Portuguese, Romanian, Russian, Slovak, Slovenian, Serbian, Swedish, Tamil, Telugu, Thai, Turkish, Ukrainian, Urdu, Vietnamese, Chinese.
* **License**: [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0)

## Availability

Command A+ (`command-a-plus-05-2026`) is now available for all Cohere users through our standard API
endpoints. For enterprise customers, [private deployment](/v2/docs/private-deployment-overview) options are
available to ensure maximum security and control over your translation workflows.

For more detailed information about Command A+, including technical specifications and implementation
examples, visit our [model documentation](/v2/docs/command-a-plus).

## Retirement of Embed v2.0 and Aya Expanse / Vision 8B

> Effective April 4, 2026, five models are no longer available on the Cohere API. Migrate to Embed v3/v4 and Command or Aya 32B alternatives.

## Retirement notice

Effective April 4, 2026, the following models are no longer available. Requests using these model IDs will fail.

Retired models:

* `embed-english-v2.0`
* `embed-english-light-v2.0`
* `embed-multilingual-v2.0`
* `c4ai-aya-expanse-8b`
* `c4ai-aya-vision-8b`

We recommend these replacements:

**Embedding tasks**

* `embed-english-v3.0`
* `embed-multilingual-v3.0`
* `embed-v4.0`

**Chat tasks**

* `command-r7b-12-2024`
* `command-a-03-2025`
* `command-a-reasoning-08-2025`

For the full announcement and lifecycle context, see the [Deprecations](/v2/docs/deprecations) page. For questions or
assistance, contact [support@cohere.com](mailto:support@cohere.com).

## Announcing the Cohere Transcribe model

> This announcement covers the release of Cohere Transcribe, Cohere's first transcription model.

We're pleased to announce the release of [Cohere Transcribe](/v2/docs/transcribe), our first transcription model.
Cohere Transcribe specializes in audio-in, text-out, automatic speech recognition (ASR).

## Technical details

* **Model name**: `cohere-transcribe-03-2026`
* **Input**: Audio waveform
* **Output**: Text
* **Languages covered**: English, German, French, Italian, Spanish, Portuguese, Greek, Dutch, Polish,
  Vietnamese, Chinese, Arabic, Japanese, Korean.
* **License**: [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0)
* **API endpoint**: [Audio Transcriptions API](/v2/reference/create-audio-transcription)

## Getting started

The model is available immediately through Cohere's [Audio Transcriptions API endpoint](/v2/reference/create-audio-transcription).
You can start transcribing audio using the following example query:

**`PYTHON`**

```python PYTHON
import cohere

co = cohere.ClientV2()

response = co.audio.transcriptions.create(
    model="cohere-transcribe-03-2026",
    language="en",
    file=open("./sample.wav", "rb"),
)

print(response)
```

## Availability

You can access Cohere Transcribe via our [API](http://dashboard.cohere.com) for free, low-setup experimentation
subject to rate limits. See the [Different Types of API Keys and Rate Limits](/v2/docs/rate-limits) page for
usage details and integration guidance.

For production deployment without rate limits, provision a dedicated [Model Vault](/v2/docs/model-vault).
This enables low-latency, private cloud inference without having to manage infrastructure. Pricing is
calculated per hour-instance, with discounted plans for longer-term commitments.
[Contact our team](https://cohere.com/contact-sales) to discuss your requirements.

## Cohere's Rerank v4.0 Model is Here!

> Release announcment for Rerank 4.0 - our new state of the art model for ranking.

We're pleased to announce the release of [Rerank 4.0](/v2/docs/rerank) our newest and most performant foundational model for ranking.

## Technical Details

* **Two model variants available:**
  * `rerank-v4.0-pro`: Optimized for state-of-the-art quality and complex use-cases
  * `rerank-v4.0-fast`: Optimized for low latency and high throughput use-cases
* **Multilingual support**: Re-rank both English and non-English documents
* **Semi-structured data support**: Re-rank JSON documents
* **Extended context length**: 32k token context window

## Example Query

**`PYTHON`**

```python PYTHON
import cohere

co = cohere.ClientV2()

query = "What is the capital of the United States?"
docs = [
    "Carson City is the capital city of the American state of Nevada. At the 2010 United States Census, Carson City had a population of 55,274.",
    "The Commonwealth of the Northern Mariana Islands is a group of islands in the Pacific Ocean that are a political division controlled by the United States. Its capital is Saipan.",
    "Charlotte Amalie is the capital and largest city of the United States Virgin Islands. It has about 20,000 people. The city is on the island of Saint Thomas.",
    "Washington, D.C. (also known as simply Washington or D.C., and officially as the District of Columbia) is the capital of the United States. It is a federal district. The President of the USA and many major national government offices are in the territory. This makes it the political center of the United States of America.",
    "Capital punishment has existed in the United States since before the United States was a country. As of 2017, capital punishment is legal in 30 of the 50 states. The federal government (including the United States military) also uses capital punishment.",
]

results = co.rerank(
    model="rerank-v4.0-pro", query=query, documents=docs, top_n=5
)
```

## Announcing Major Command Deprecations

> This announcement covers a series of major deprecations, including of classic Command models, several parameters, and entire endpoints.

As part of our ongoing commitment to delivering advanced AI solutions, we are deprecating the following models, features, and API endpoints:

Deprecated Models:

* `command-r-03-2024`  (and the alias `command-r`)
* `command-r-plus-04-2024`  (and the alias `command-r-plus`)
* `command-light`
* `command`
* `summarize` (Refer to [the migration guide](https://docs.cohere.com/docs/summarizing-text#migration-from-summarize-to-chat-endpoint) for alternatives).

For command model replacements, we recommend you use `command-r-08-2024`, `command-r-plus-08-2024`, or `command-a-03-2025` (which is the strongest-performing model across domains) instead.

Retired Fine-Tuning Capabilities:
All fine-tuning options via dashboard and API for models including `command-light`, `command`, `command-r`, `classify`, and `rerank` are being retired. Previously fine-tuned models will no longer be accessible.

Deprecated Features and API Endpoints:

* `/v1/connectors` (Managed connectors for RAG)
* `/v1/chat` parameters: `connectors`, `search_queries_only`
* `/v1/generate` (Legacy generative endpoint)
* `/v1/summarize` (Legacy summarization endpoint)
* `/v1/classify`
* Slack App integration
* Coral Web UI (chat.cohere.com and coral.cohere.com)

For questions, reach out to [support@cohere.com](mailto:support@cohere.com)

## Announcing Cohere's Command A Translate Model

> This announcement covers the release of Command A Translate, Cohere's most powerful translation model.

We're excited to announce the release of **Command A Translate**, Cohere's first machine translation model. It achieves state-of-the-art performance at producing accurate, fluent translations across 23 languages.

## Key Features

* **23 supported languages**: English, French, Spanish, Italian, German, Portuguese, Japanese, Korean, Chinese, Arabic, Russian, Polish, Turkish, Vietnamese, Dutch, Czech, Indonesian, Ukrainian, Romanian, Greek, Hindi, Hebrew, and Persian
* **111 billion parameters** for superior translation quality
* **16K token context length** (8K input + 8K output) for handling longer texts
* **Optimized for deployment** on 1-2 GPUs (A100s/H100s)
* **Secure deployment options** for sensitive data translation

## Getting Started

The model is available immediately through Cohere's Chat API endpoint. You can start translating text with simple prompts or integrate it programmatically into your applications.

```python
from cohere import ClientV2

co = ClientV2(api_key="<YOUR API KEY>")

response = co.chat(
    model="command-a-translate-08-2025",
    messages=[
        {
            "role": "user",
            "content": "Translate this text to Spanish: Hello, how are you?",
        }
    ],
)
```

## Availability

Command A Translate (`command-a-translate-08-2025`) is now available for all Cohere users through our standard API endpoints. For enterprise customers, [private deployment](https://docs.cohere.com/docs/private-deployment-overview) options are available to ensure maximum security and control over your translation workflows.

For more detailed information about Command A Translate, including technical specifications and implementation examples, visit our [model documentation](/v2/docs/command-a-translate).

## Announcing Cohere's Command A Reasoning Model

> This announcement covers the release of Command A Reasoning, Cohere's first model able to engage in thinking and reasoning.

We’re excited to announce the release of **Command A Reasoning**, a hybrid reasoning model designed to excel at complex agentic tasks, in English and 22 other languages. With 111 billion parameters and a 256K context length, this model brings advanced reasoning capabilities to your applications through the familiar Command API interface.

**Key Features**

* **Tool Use**: Provides the strongest tool use performance out of the Command family of models.
* **Agentic Applications**: Demonstrates proactive problem-solving, autonomously using tools and resources to complete highly complex tasks.
* **Multilingual**: With 23 languages supported, the model solves reasoning and agentic problems in the language your business operates in.

**Technical Specifications**

* **Model Name**: `command-a-reasoning-08-2025`
* **Context Length**: 256K tokens
* **Maximum Output**: 32K tokens
* **API Endpoint**: Chat API

## Getting Started

Integrating Command A Reasoning is straightforward using the Chat API. Here’s a non-streaming example:

**`PYTHON`**

```python PYTHON
from cohere import ClientV2

co = ClientV2("<YOUR_API_KEY>")

prompt = """
Alice has 3 brothers and she also has 2 sisters. How many sisters does Alice's brother have?
"""

response = co.chat(
    model="command-a-reasoning-08-2025",
    messages=[
        {
            "role": "user",
            "content": prompt,
        }
    ],
)

for content in response.message.content:
    if content.type == "thinking":
        print("Thinking:", content.thinking)

    if content.type == "text":
        print("Response:", content.text)
```

**`PYTHON (Streaming)`**

```python PYTHON (Streaming)
from cohere import ClientV2

co = ClientV2(api_key="<YOUR_API_KEY>")

prompt = """
Alice has 3 brothers and she also has 2 sisters. How many sisters does Alice's brother have?
"""

response = co.chat_stream(
    model="command-a-reasoning-08-2025",
    messages=[
        {
            "role": "user",
            "content": prompt,
        }
    ],
)
for event in response:
    if event.type == "content-delta":
        if event.delta.message.content.thinking:
            print(event.delta.message.content.thinking, end="")
        if event.delta.message.content.text:
            print(event.delta.message.content.text, end="")
```

**Customization Options**

You can enable and disable thinking capabilities using the `thinking` parameter, and steer the model's output with a flexible user-controlled thinking budget; for more details on token budgets, advanced configurations, and best practices, refer to our dedicated [Reasoning documentation](/v2/docs/reasoning).

## Announcing Cohere's Command A Vision Model

> This announcement covers the release of Command A Vision, Cohere's first model able to understand and interpret image inputs.

We're excited to announce the release of **Command A Vision**, Cohere's first commercial model capable of understanding and interpreting visual data alongside text. This addition to our Command family brings enterprise-grade vision capabilities to your applications with the same familiar Command API interface.

## Key Features

### Multimodal Capabilities

* **Text + Image Processing**: Combine text prompts with image inputs
* **Enterprise-Focused Use Cases**: Optimized for business applications like document analysis, chart interpretation, and OCR
* **Multiple Languages**: Officially supports English, Portuguese, Italian, French, German, and Spanish

### Technical Specifications

* **Model Name**: `command-a-vision-07-2025`
* **Context Length**: 128K tokens
* **Maximum Output**: 8K tokens
* **Image Support**: Up to 20 images per request (or 20MB total)
* **API Endpoint**: Chat API

## What You Can Do

Command A Vision excels in enterprise use cases including:

* **📊 Chart & Graph Analysis**: Extract insights from complex visualizations
* **📋 Table Understanding**: Parse and interpret data tables within images
* **📄 Document OCR**: Optical character recognition with natural language processing
* **🌐 Image Processing for Multiple Languages**: Handle text in images across multiple languages
* **🔍 Scene Analysis**: Identify and describe objects within images

## 💻 Getting Started

The API structure is identical to our existing Command models, making integration straightforward:

```python
import cohere

co = cohere.Client("your-api-key")

response = co.chat(
    model="command-a-vision-07-2025",
    messages=[
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": "Analyze this chart and extract the key data points",
                },
                {
                    "type": "image_url",
                    "image_url": {"url": "your-image-url"},
                },
            ],
        }
    ],
)
```

There's much more to be said about working with images, various limitations, and best practices, which you can find in our dedicated [Command A Vision](https://docs.cohere.com/docs/command-a-vision) and [Image Inputs](https://docs.cohere.com/docs/image-inputs) documents.

## Announcing Cutting-Edge Cohere Models on OCI

> This announcement covers the release of Command A, Rerank v3.5, and Embed v3.0 multimodal on Oracle Cloud Infrastructure's platform.

We are thrilled to announce that the Oracle Cloud Infrastructure (OCI) Generative AI service now supports Cohere Command A, Rerank v3.5, Embed v3.0 multimodal. This marks a major advancement in providing OCI's customers with enterprise-ready AI solutions.

Command A 03-2025 is the most performant Command model to date, delivering 150% of the throughput of its predecessor on only two GPUs.

Embed v3.0 is a cutting-edge AI search model enhanced with multimodal capabilities, allowing it to generate embeddings from both text and images.

Rerank 3.5, Cohere's newest AI search foundation model, is engineered to improve the precision of enterprise search and retrieval-augmented generation (RAG) systems across a wide range of data formats (such as lengthy documents, emails, tables, JSON, and code) and in over 100 languages.

Check out [Oracle's announcement](https://blogs.oracle.com/ai-and-datascience/post/cohere-command-a-rerank-oci-gen-ai) and [documentation](https://docs.oracle.com/en-us/iaas/Content/generative-ai/pretrained-models.htm) for more details.

## Announcing Embed Multimodal v4

> Release of Embed Multimodal v4, a performant search model, with Matryoshka embeddings and a 128k context length.

We’re thrilled to announce the release of [Embed 4](https://docs.cohere.com/docs/cohere-embed), the most recent entrant into the Embed family of enterprise-focused [large language models](https://docs.cohere.com/docs/the-cohere-platform#large-language-models-llms) (LLMs).

Embed v4 is Cohere’s most performant search model to date, and supports the following new features:

1. Matryoshka Embeddings in the following dimensions: '\[256, 512, 1024, 1536]'
2. Unified Embeddings produced from mixed modality input (i.e. a single payload of image(s) and text(s))
3. Context length of 128k

Embed v4 achieves state of the art in the following areas:

1. Text-to-text retrieval
2. Text-to-image retrieval
3. Text-to-mixed modality retrieval (from e.g. PDFs)

Embed v4 is available today on the [Cohere Platform](https://docs.cohere.com/docs/the-cohere-platform), [AWS Sagemaker](https://docs.cohere.com/docs/amazon-sagemaker-setup-guide#embeddings), and [Azure AI Foundry](https://docs.cohere.com/docs/cohere-on-microsoft-azure#embeddings). For more information, check out our [dedicated blog post](https://cohere.com/blog/embed-4).

_Showing the 20 most recent of 70 entries. Append `/llms.txt` to the changelog URL for the complete index._