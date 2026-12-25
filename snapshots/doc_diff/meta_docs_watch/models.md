# Models

Meta ships nine model lines. [Muse Wonder](https://dev.meta.ai/docs/models#muse-wonder), [Muse Spark](https://dev.meta.ai/docs/models#muse-spark), [Muse Ember](https://dev.meta.ai/docs/models#muse-ember), [Muse Image](https://dev.meta.ai/docs/models#muse-image), [Muse Video](https://dev.meta.ai/docs/models#muse-video), [Muse Voice Transcribe](https://dev.meta.ai/docs/models#muse-voice-transcribe), [Muse Realtime Voice](https://dev.meta.ai/docs/models#muse-realtime-voice), and [Segment Anything Model (SAM)](https://dev.meta.ai/docs/models#sam-3) are hosted on Meta Model API; [Muse Glimmer](https://dev.meta.ai/docs/models#muse-glimmer) is open-weight and runs on your own hardware. Muse Spark also has an open-weight release, [Muse Spark Open](https://dev.meta.ai/docs/models#muse-spark-open). Pick one by what you're building, then read its section to learn more. To decide between Muse Wonder, Muse Spark, and Muse Ember, see [Choose a model](https://dev.meta.ai/docs/choose-a-model).

## Models at a glance

| Use case                                                              | Model                                                                                                                                                                          | Input                                                                        | Output                   | API endpoints                                                                                                                                                                               |
| :-------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :--------------------------------------------------------------------------- | :----------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Agentic work, coding, and reasoning                                   | [Muse Wonder](https://dev.meta.ai/docs/models#muse-wonder), [Muse Spark](https://dev.meta.ai/docs/models#muse-spark), [Muse Ember](https://dev.meta.ai/docs/models#muse-ember) | Text, image, video, audio, and PDF                                           | Text                     | [Responses](https://dev.meta.ai/docs/protocols/responses), [Chat Completions](https://dev.meta.ai/docs/protocols/chat-completions), [Messages](https://dev.meta.ai/docs/protocols/messages) |
| Image generation and editing                                          | [Muse Image](https://dev.meta.ai/docs/models#muse-image)                                                                                                                       | Text and image                                                               | Image                    | [Responses](https://dev.meta.ai/docs/protocols/responses) (`muse-image-1.0`), [Image generation](https://dev.meta.ai/docs/muse-image)                                                       |
| Video generation and editing                                          | [Muse Video](https://dev.meta.ai/docs/models#muse-video)                                                                                                                       | Text, image, video, and audio                                                | Video with audio         | [Video generation](https://dev.meta.ai/docs/muse-video)                                                                                                                                     |
| Speech to text                                                        | [Muse Voice Transcribe](https://dev.meta.ai/docs/models#muse-voice-transcribe)                                                                                                 | Audio                                                                        | Text (transcription)     | [Transcribe](https://dev.meta.ai/docs/speech-to-text)                                                                                                                                       |
| Spoken conversation and voice agents                                  | [Muse Realtime Voice](https://dev.meta.ai/docs/models#muse-realtime-voice)                                                                                                     | Audio                                                                        | Audio, with a transcript | [Speech to speech](https://dev.meta.ai/docs/muse-realtime-voice)                                                                                                                            |
| Image and video segmentation                                          | [Segment Anything Model](https://dev.meta.ai/docs/models#sam-3)                                                                                                                | Text prompt, image, and video                                                | Text (geometry)          | [Responses](https://dev.meta.ai/docs/protocols/responses), [Segmentation](https://dev.meta.ai/docs/sam/overview)                                                                            |
| Self-hosted or provider-hosted agentic and coding work; post-training | [Muse Spark Open](https://dev.meta.ai/docs/models#muse-spark-open)                                                                                                             | Text, image, video, and audio                                                | Text                     | None ([self-host](https://dev.meta.ai/docs/muse-spark-open/deploy) or a [hosted provider](https://dev.meta.ai/docs/muse-spark-open/deploy#hosted-providers))                                |
| Local agentic and coding work; self-hosted inference; post-training   | [Muse Glimmer](https://dev.meta.ai/docs/models#muse-glimmer)                                                                                                                   | Text, image, and video (Muse Glimmer 1.5); text and image (Muse Glimmer 1.0) | Text                     | None ([self-host](https://dev.meta.ai/docs/muse-glimmer/deploy))                                                                                                                            |

> **NOTE: Availability by country**
>
> Model availability can vary by country. See the [Geographic Use Policy](https://dev.meta.ai/legal/geographic-use-policy) for country-specific restrictions.

## Muse Wonder

Muse Wonder is Meta's most capable model, built for complex software engineering and long-horizon agentic work. It makes and verifies changes across many files in real repositories, and it plans, delegates to sub-agents, calls tools in parallel, and recovers from errors across many steps. Muse Wonder is in preview.

| Model ID          | Input                          | Output | Context window   |
| :---------------- | :----------------------------- | :----- | :--------------- |
| `muse-wonder-1.0` | Text, image, video, audio, PDF | Text   | 1,048,576 tokens |

Muse Wonder comes in two variants: Muse Wonder on Model API and in [Muse Code](https://dev.meta.ai/docs/muse-code), and the higher-capability Muse Wonder Full in Muse Code only. See the [Muse Wonder](https://dev.meta.ai/docs/muse-wonder) page for specs, recommended settings, and availability.

## Muse Spark

Muse Spark is Meta's model for agentic and coding work at scale, such as multi-step tool loops, software engineering assistants, and long-context reasoning. It comes in three versions, and Muse Spark 1.3 is recommended for new work.

| Model ID                                             | Input                          | Output | Context window   |
| :--------------------------------------------------- | :----------------------------- | :----- | :--------------- |
| `muse-spark-1.3`, `muse-spark-1.2`, `muse-spark-1.1` | Text, image, video, audio, PDF | Text   | 1,048,576 tokens |

See the [Muse Spark](https://dev.meta.ai/docs/muse-spark) page for every version, recommended settings, and availability.

## Muse Ember

Muse Ember is the efficient execution model in the Muse family, built for high-volume, repeated work: sub-agent tasks, tool calls, routing, and processing large collections of images, files, and records. It takes the same requests as Muse Spark at a lower price per token. Pair it with Muse Spark or Muse Wonder: the larger model plans, and Muse Ember handles the volume. It comes in two versions, and Muse Ember 1.1 is recommended for new work.

| Model ID                           | Input                          | Output |
| :--------------------------------- | :----------------------------- | :----- |
| `muse-ember-1.1`, `muse-ember-1.0` | Text, image, video, audio, PDF | Text   |

On Model API, Muse Ember runs in Standard mode only. See the [Muse Ember](https://dev.meta.ai/docs/muse-ember) page for every version, specs, recommended uses, and availability.

## Muse Image

Muse Image is Meta's image generation model line. Send a text prompt (and optional reference images) and get an image back, or send an image with an instruction to edit it. Each model handles both generation and editing, and Muse Image 1.0 is agentic, so it can search the web for visual references and current facts and run code to build layouts before it renders.

| Model ID         | Input                       | Output |
| :--------------- | :-------------------------- | :----- |
| `muse-image-2.0` | Text, up to 10 input images | Image  |
| `muse-image-1.0` | Text, image                 | Image  |

Muse Image 2 generates images on [`/v1/images/generations`](https://dev.meta.ai/docs/api-reference/images/create-image) and edits them on [`/v1/images/edits`](https://dev.meta.ai/docs/api-reference/images/edit-image), with up to 10 input images in one request, such as a character from one image in the setting of another. Use it to make reference images for [Muse Video 2](https://dev.meta.ai/docs/models#muse-video). See the [Muse Image 2](https://dev.meta.ai/docs/muse-image) guide.

Reach Muse Image 1 two ways: the [Responses API](https://dev.meta.ai/docs/protocols/responses) for conversational, multi-turn editing, or the single-shot [`/v1/images/generations`](https://dev.meta.ai/docs/api-reference/images/create-image) and [`/v1/images/edits`](https://dev.meta.ai/docs/api-reference/images/edit-image) endpoints for one-off calls. See [Muse Image 1](https://dev.meta.ai/docs/muse-image#muse-image-1) to get started.

## Muse Video

Muse Video is Meta's video generation model line. It generates video with audio from a text prompt and reference images, video and audio, continues a clip into the next shot, and edits existing video.

| Model ID         | Input                                                                  | Output                 |
| :--------------- | :--------------------------------------------------------------------- | :--------------------- |
| `muse-video-2.0` | Text, up to 20 reference images, up to 5 reference videos, voice clips | Video with audio (MP4) |

Generation is asynchronous on `/v1/videos`: create a job, poll it, then download the clip. See the [Video generation](https://dev.meta.ai/docs/muse-video) guide to get started.

## Muse Voice Transcribe

Muse Voice Transcribe is Meta's speech-to-text model on Meta Model API. Use it to transcribe live audio streams or supported audio files.

| Model ID                    | Input | Output          |
| :-------------------------- | :---- | :-------------- |
| `muse-voice-transcribe-1.0` | Audio | Text transcript |

Muse Voice Transcribe is built for real-time speech products: voice agents, meeting and call intelligence, live transcription, dictation, captioning, and high-volume transcription. It supports streaming speaker diarization, native endpointing and voice activity detection, contextual and keyword biasing, 25 evaluated languages with code-switching, and turn-level timestamps.

It returns transcript text and does not synthesize speech; for spoken conversations, use [Muse Realtime Voice](https://dev.meta.ai/docs/models#muse-realtime-voice). It does not provide word-level timestamps, sound event detection, or emotion detection.

Reach Muse Voice Transcribe two ways: the realtime WebSocket endpoint (`wss://api.meta.ai/v1/asr/realtime`) for live audio, or the file endpoint ([`POST /v1/asr/transcribe`](https://dev.meta.ai/docs/api-reference/voice/transcribe)) for a recording you already have.

Start with the [Muse Voice Transcribe guide](https://dev.meta.ai/docs/speech-to-text). See [Pricing and rate limits](https://dev.meta.ai/docs/pricing-rate-limits#muse-voice-transcribe-pricing) for audio pricing.

## Muse Realtime Voice

Muse Realtime Voice is Meta's speech-to-speech model on Meta Model API. It holds a live spoken conversation over a WebSocket, taking turns with the user, and hands reasoning and tool calls to your own agent or to a Muse model through the Responses API. It's available in 11 languages: English, French, German, Spanish, Portuguese, Italian, Mandarin, Japanese, Korean, Hindi and Malay.

| Model ID                  | Input | Output                   |
| :------------------------ | :---- | :----------------------- |
| `muse-realtime-voice-1.0` | Audio | Audio, with a transcript |

Start with the [Muse Realtime Voice guide](https://dev.meta.ai/docs/muse-realtime-voice).

## Segment Anything Model

SAM 3.1 is Meta's segmentation model on Meta Model API. Give it a short noun phrase such as "yellow school bus" with an image or video, and it returns every match as a box and a pixel-accurate mask. Or mark specific objects with boxes, points, or masks to segment only those objects. One model handles both stills and clips, and in video it follows each object across frames.

| Model ID  | Input                     | Output          |
| :-------- | :------------------------ | :-------------- |
| `sam-3.1` | Text prompt, image, video | Boxes and masks |

Reach SAM 3.1 over the [Responses API](https://dev.meta.ai/docs/protocols/responses) ([`POST /v1/responses`](https://dev.meta.ai/docs/api-reference/responses/create-response)), and upload clips through the [Files API](https://dev.meta.ai/docs/file-handling) when you segment them more than once. See the [SAM overview](https://dev.meta.ai/docs/sam/overview) to get started.

## Muse Spark Open

Muse Spark Open is the open-weight release of Muse Spark: an 816B-parameter mixture-of-experts model with 42B active parameters. You don't call it over Model API. Download the weights and serve them through a runtime such as SGLang, vLLM, TensorRT-LLM, or llama.cpp, or call it through a hosted inference provider.

Muse Spark Open lives in the [Open-weight models](https://dev.meta.ai/docs/open-weight-models) section:

- **[Muse Spark Open overview](https://dev.meta.ai/docs/muse-spark-open)**: checkpoints, hardware, license, and launch partners.
- **[Get the model](https://dev.meta.ai/docs/muse-spark-open/get-the-model)**: download the BF16 or NVFP4 weights.
- **[Run inference](https://dev.meta.ai/docs/muse-spark-open/deploy)**: serve it on your own GPUs or call a hosted provider.
- **[Post-training](https://dev.meta.ai/docs/muse-spark-open/post-training)**: adapt it with supervised fine-tuning (SFT) or reinforcement learning (RL).

## Muse Glimmer

Muse Glimmer is Meta's open-weight multimodal model line, built to run on your own hardware. Muse Glimmer 1.5 is the latest version, with video input, a 1,048,576-token context window, and quantization-aware checkpoints; Muse Glimmer 1.0 stays available. You run it yourself instead of calling it over Model API: download the weights and serve them through a runtime such as vLLM, SGLang, llama.cpp, or ExecuTorch.

Muse Glimmer lives in the [Open-weight models](https://dev.meta.ai/docs/open-weight-models) section, covering how to get, prompt, deploy, and customize the model:

- **[Muse Glimmer overview](https://dev.meta.ai/docs/muse-glimmer)**: versions, architecture, license, and launch partners.
- **[Get the model](https://dev.meta.ai/docs/muse-glimmer/get-the-model)**: pick a version and a checkpoint, and download it.
- **[Run Muse Glimmer locally with Muse Inference](https://dev.meta.ai/docs/muse-glimmer/muse-inference)**: a local server, or your coding agent, on a Mac or a Linux GPU machine.
- **[Run inference](https://dev.meta.ai/docs/muse-glimmer/deploy)**: pick a runtime and serve it locally.
- **[Post-training](https://dev.meta.ai/docs/muse-glimmer/post-training)**: adapt it to your domain with supervised fine-tuning (SFT) or reinforcement learning (RL).

## List models via the API

Query the catalog programmatically when you need to check what's enabled for your team. This returns the API-hosted models; self-hosted Muse Glimmer isn't included.

**Python (OpenAI SDK)**

```python
import os

from openai import OpenAI

client = OpenAI(
    base_url="https://api.meta.ai/v1",
    api_key=os.environ["MODEL_API_KEY"],
)

response = client.models.list()

print(response.model_dump_json(indent=2))
```

**TypeScript (OpenAI SDK)**

```typescript
import OpenAI from 'openai';

const apiKey = process.env.MODEL_API_KEY;
if (!apiKey) {
  throw new Error('MODEL_API_KEY is not set');
}

const client = new OpenAI({
  baseURL: 'https://api.meta.ai/v1',
  apiKey,
});

const models = await client.models.list();

console.log(JSON.stringify({ object: models.object, data: models.data }, null, 2));
```

**Python (requests)**

```python
import json
import os

import requests

response = requests.get(
    "https://api.meta.ai/v1/models",
    headers={"Authorization": f"Bearer {os.environ['MODEL_API_KEY']}"},
)
response.raise_for_status()
print(json.dumps(response.json(), indent=2))
```

**curl**

```shell
curl -X GET "https://api.meta.ai/v1/models" \
  -H "Authorization: Bearer $MODEL_API_KEY"
```

The response returns models sorted newest-first by creation time, with the model ID as a stable tiebreaker. Each object includes a `created` field — the Unix timestamp in seconds for when the model was added to the registry. `GET /v1/models/{model}` returns the same `created` value for a single model.

## See also

- [Pricing and rate limits](https://dev.meta.ai/docs/pricing-rate-limits): per-token rates and rate limits for each model
- [Subscriptions](https://dev.meta.ai/docs/muse-code/subscriptions): Muse Code plans and what each one includes