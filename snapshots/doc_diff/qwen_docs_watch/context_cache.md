Context caching reuses the computation for content shared at the start of multiple requests. Reusing this common prefix can reduce latency and input costs without affecting response quality.
Models that support [implicit caching](/help/en/model-studio/context-cache#2317ea09cfxok) use it by default. Use [explicit caching](/help/en/model-studio/context-cache#825f201c5fy6o) to choose which content to reuse for a set time. Each request uses one caching mode.

| Feature | Explicit cache | Implicit cache |
| --- | --- | --- |
| How it works | Set a breakpoint at the end of the fixed content. Some models support [automatic breakpoints](/help/en/model-studio/explicit-cache-qwen4#advanced). | The service automatically matches prefixes. You can’t disable implicit caching. A hit isn’t guaranteed. |
| Minimum prefix | 1,024 tokens | 1,024 tokens for models deployed by Model Studio and 512 for GLM models deployed by Zhipu. See [cache hit requirements](/help/en/model-studio/context-cache#cf508f91cc3x4). |
| Time to live (TTL) | 5 minutes by default. Some models support [1 hour](/help/en/model-studio/context-cache#explicit-cache-ttl). | No fixed TTL. The system periodically clears unused entries. |
| Input cost | Writes, reads, and standard input have separate rates. The [write rate](https://modelstudio.console.alibabacloud.com/ap-southeast-1/model/market) depends on the TTL. See the [explicit cache billing example](/help/en/model-studio/context-cache#904e3da8aatwp). | You pay for cache reads and standard input. There’s no extra write fee. See the [implicit cache billing example](/help/en/model-studio/context-cache#7768a4362ailr). |
| Supported models | [Models that support explicit caching](/help/en/model-studio/context-cache#29f4500309mmr) | [Models that support implicit caching](/help/en/model-studio/context-cache#3a87ca9564291) |
When you enable [session caching](/help/en/model-studio/context-cache#7fc35587e9byq) in the Responses API, the service uses explicit caching if the model supports it. If the model supports only implicit caching, the implicit cache read rate applies.
Provisioned Throughput Unit (PTU) deployments support context caching. Cache hits consume capacity based on the [cache conversion factor](/help/en/model-studio/tpm-reservation-long-input#tpm-long-input-conversion-h2).

## Explicit cache
Explicit caching lets you reuse the computation for the beginning of your input. A **cache breakpoint** marks where that reusable content ends.
- **For follow-up questions**, enable [session caching](/help/en/model-studio/context-cache#7fc35587e9byq) on every Responses API request. After the first turn, provide only the previous response ID and the new question.
- **For independent questions**, [set a breakpoint manually](/help/en/model-studio/context-cache#e6a07a16d4o9z) after the fixed content, such as system instructions or reference material. Send the full content each time and change only the question after the breakpoint.

### Explicit caching examples
The example generates an inventory list and checks a different product in each request. A **Cached** count above 0 on the second line confirms a cache hit.
Set `DASHSCOPE_API_KEY` to your [API key](https://modelstudio.console.alibabacloud.com/ap-southeast-1/model/settings/api-key) for Singapore. Replace `{WorkspaceId}` with your [workspace ID](https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/workspace). The curl examples also require Bash and jq.

#### Responses API
- Send the `x-dashscope-session-cache: enable` header on every request to turn on [session caching](/help/en/model-studio/compatibility-with-openai-responses-api#example-session-cache-title). The header defaults to `disable`.
- Send the inventory list and the first question. Keep the default `store=true` so that you can [reference this response by ID](/help/en/model-studio/context-cache#faq-ttl-h3) on the next turn.
- Send only the new question and set `previous_response_id` to the top-level `id` from the first response. This parameter alone doesn’t enable session caching.
```
import os
import time
from openai import OpenAI

session_client = OpenAI(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
    default_headers={"x-dashscope-session-cache": "enable"},
)

# Generate an inventory list with more than 1,024 tokens.
stock = "\n".join(f"Item A{i:03d} has {i * 3} units in stock." for i in range(1, 121))
first = session_client.responses.create(
    model="qwen4-max",
    input=stock + "\nHow many units of A037 are in stock? Reply with a number only.",
)

# Send only the follow-up question and the previous response ID.
time.sleep(0.3)
second = session_client.responses.create(
    model="qwen4-max",
    previous_response_id=first.id,
    input="How many units of A038 are in stock? Reply with a number only.",
)

for response in (first, second):
    details = response.usage.input_tokens_details
    print("Stock", response.output_text, "Input", response.usage.input_tokens,
          "Written", details.cache_write_tokens, "Cached", details.cached_tokens)
```
```
import OpenAI from "openai";

const sessionClient = new OpenAI({
    apiKey: process.env.DASHSCOPE_API_KEY,
    baseURL: "https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
    defaultHeaders: { "x-dashscope-session-cache": "enable" },
});

const stock = Array.from({ length: 120 }, (_, i) => {
    const id = String(i + 1).padStart(3, "0");
    return "Item A" + id + " has " + (i + 1) * 3 + " units in stock.";
}).join("\n");

const first = await sessionClient.responses.create({
    model: "qwen4-max",
    input: stock + "\nHow many units of A037 are in stock? Reply with a number only.",
});

await new Promise(resolve => setTimeout(resolve, 300));
const second = await sessionClient.responses.create({
    model: "qwen4-max",
    previous_response_id: first.id,
    input: "How many units of A038 are in stock? Reply with a number only.",
});

for (const response of [first, second]) {
    const details = response.usage.input_tokens_details;
    console.log("Stock", response.output_text, "Input", response.usage.input_tokens,
        "Written", details.cache_write_tokens, "Cached", details.cached_tokens);
}
```
```
url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/responses"
stock=$(for i in {1..120}; do
  printf 'Item A%03d has %d units in stock.\n' "$i" "$((i * 3))"
done)

request() {
  curl -fsS "$url" \
    -H "Authorization: Bearer $DASHSCOPE_API_KEY" \
    -H "Content-Type: application/json" \
    -H "x-dashscope-session-cache: enable" \
    -d @-
}

show_usage() {
  jq -r '
    .usage as $u |
    .output[].content[]? | select(.type == "output_text") |
    "Stock \(.text) Input \($u.input_tokens) " +
    "Written \($u.input_tokens_details.cache_write_tokens) Cached \($u.input_tokens_details.cached_tokens)"'
}

first=$(jq -n --arg stock "$stock" '{
  model: "qwen4-max",
  input: ($stock + "\nHow many units of A037 are in stock? Reply with a number only.")
}' | request)
printf '%s\n' "$first" | show_usage
id=$(printf '%s\n' "$first" | jq -er '.id')

sleep 0.3
jq -n --arg id "$id" '{
  model: "qwen4-max",
  previous_response_id: $id,
  input: "How many units of A038 are in stock? Reply with a number only."
}' | request | show_usage
```
**Sample output**
```
Stock 111 Input 1840 Written 1834 Cached 0
Stock 114 Input 1873 Written 33 Cached 1834
```
The second request omits the inventory list, but its 1,873 input tokens (`usage.input_tokens`) still include the conversation history.
- **1,834** came from the cache (`usage.input_tokens_details.cached_tokens`).
- **33** were written to the cache (`usage.input_tokens_details.cache_write_tokens`).
- The remaining **6** were billed at the standard input rate.

#### DashScope
Send the full inventory list in the system message both times. Set `cache_control` on the text block containing the list. The service creates the cache entry after the model responds, so wait for the first response before sending the next question.
```
# DashScope Python SDK 2.x
import os
import dashscope

client = dashscope.Client(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    workspace="{WorkspaceId}",
    region="ap-southeast-1",
)

stock = "\n".join(f"Item A{i:03d} has {i * 3} units in stock." for i in range(1, 121))
prefix = {
    "type": "text",
    "text": stock,
    "cache_control": {"type": "ephemeral"},
}
questions = [
    "How many units of A037 are in stock? Reply with a number only.",
    "How many units of A038 are in stock? Reply with a number only.",
]

for question in questions:
    response = client.multimodal.chat.create(
        model="qwen4-max",
        messages=[
            {"role": "system", "content": [prefix]},
            {"role": "user", "content": [{"text": question}]},
        ],
    )
    details = response.usage.prompt_tokens_details
    print("Stock", response.output_text, "Input", response.usage.input_tokens,
          "Written", details["cache_creation_input_tokens"], "Cached", details["cached_tokens"])
```
```
// Main.java (DashScope Java SDK 3.x)
import com.alibaba.dashscope.DashScopeClient;
import com.alibaba.dashscope.types.multimodal.ContentPart;
import com.alibaba.dashscope.types.multimodal.MultimodalChatCreateParams;
import com.alibaba.dashscope.types.multimodal.MultimodalMessage;
import java.util.List;
import java.util.Map;
import java.util.StringJoiner;

public class Main {
    public static void main(String[] args) {
        StringJoiner stock = new StringJoiner("\n");
        for (int i = 1; i <= 120; i++) {
            stock.add("Item A%03d has %d units in stock.".formatted(i, i * 3));
        }
        var prefix = ContentPart.text(stock.toString())
                .withValue("cache_control", Map.of("type", "ephemeral"));
        var system = MultimodalMessage.system(List.of(prefix));
        var questions = List.of(
                "How many units of A037 are in stock? Reply with a number only.",
                "How many units of A038 are in stock? Reply with a number only.");

        try (var client = DashScopeClient.builder()
                .apiKey(System.getenv("DASHSCOPE_API_KEY"))
                .workspace("{WorkspaceId}")
                .region("ap-southeast-1")
                .build()) {
            for (String question : questions) {
                var user = MultimodalMessage.user(List.of(ContentPart.text(question)));
                var response = client.multimodal().chat().create(
                        MultimodalChatCreateParams.builder()
                                .model("qwen4-max")
                                .messages(List.of(system, user))
                                .build());
                var usage = response.getUsage();
                var details = (Map<?, ?>) usage.getExtra().get("prompt_tokens_details");
                System.out.printf("Stock %s Input %d Written %s Cached %s%n",
                        response.outputText(), usage.getInputTokens(),
                        details.get("cache_creation_input_tokens"), details.get("cached_tokens"));
            }
        }
    }
}
```
```
url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
stock=$(for i in {1..120}; do
  printf 'Item A%03d has %d units in stock.\n' "$i" "$((i * 3))"
done)

for question in \
  "How many units of A037 are in stock? Reply with a number only." \
  "How many units of A038 are in stock? Reply with a number only."
do
  jq -n --arg stock "$stock" --arg question "$question" '{
    model: "qwen4-max",
    input: {messages: [
      {role: "system", content: [{
        type: "text",
        text: $stock,
        cache_control: {type: "ephemeral"}
      }]},
      {role: "user", content: [{text: $question}]}
    ]}
  }' | curl -fsS "$url" \
    -H "Authorization: Bearer $DASHSCOPE_API_KEY" \
    -H "Content-Type: application/json" \
    -d @- | jq -r '
      .usage.prompt_tokens_details as $u |
      .output.choices[0].message.content[0].text as $answer |
      "Stock \($answer) Input \(.usage.input_tokens) " +
      "Written \($u.cache_creation_input_tokens) Cached \($u.cached_tokens)"'
done
```
**Sample output**
```
Stock 111 Input 1808 Written 1779 Cached 0
Stock 114 Input 1808 Written 0 Cached 1779
```
The first request wrote 1,779 tokens to the cache. The second read all 1,779. The total in `usage.input_tokens` includes cache reads, leaving `1,808 − 1,779 = 29` standard input tokens on the second request.
In `usage.prompt_tokens_details`, `cache_creation_input_tokens` counts tokens written and `cached_tokens` counts tokens read.

#### Anthropic-compatible
Send the full inventory list in `system` both times. Set `cache_control` on the text block containing the list. The service creates the cache entry after the model responds, so wait for the first response before changing the question in `messages`.
```
import os
from anthropic import Anthropic

client = Anthropic(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/apps/anthropic",
)

stock = "\n".join(f"Item A{i:03d} has {i * 3} units in stock." for i in range(1, 121))
prefix = {
    "type": "text",
    "text": stock,
    "cache_control": {"type": "ephemeral"},
}
questions = [
    "How many units of A037 are in stock? Reply with a number only.",
    "How many units of A038 are in stock? Reply with a number only.",
]

for question in questions:
    response = client.messages.create(
        model="qwen4-max",
        max_tokens=2048,
        system=[prefix],
        messages=[{"role": "user", "content": question}],
    )
    usage = response.usage
    answer = "".join(block.text for block in response.content if block.type == "text")
    written = usage.cache_creation_input_tokens or 0
    cached = usage.cache_read_input_tokens or 0
    total = usage.input_tokens + written + cached
    print("Stock", answer, "Input", total, "Written", written, "Cached", cached)
```
```
import Anthropic from "@anthropic-ai/sdk";

const client = new Anthropic({
    apiKey: process.env.DASHSCOPE_API_KEY,
    baseURL: "https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/apps/anthropic",
});

const stock = Array.from({ length: 120 }, (_, i) => {
    const id = String(i + 1).padStart(3, "0");
    return "Item A" + id + " has " + (i + 1) * 3 + " units in stock.";
}).join("\n");
const prefix = {
    type: "text",
    text: stock,
    cache_control: { type: "ephemeral" },
};
const questions = [
    "How many units of A037 are in stock? Reply with a number only.",
    "How many units of A038 are in stock? Reply with a number only.",
];

for (const question of questions) {
    const response = await client.messages.create({
        model: "qwen4-max",
        max_tokens: 2048,
        system: [prefix],
        messages: [{ role: "user", content: question }],
    });
    const usage = response.usage;
    const answer = response.content.filter(block => block.type === "text")
        .map(block => block.text).join("");
    const written = usage.cache_creation_input_tokens ?? 0;
    const cached = usage.cache_read_input_tokens ?? 0;
    const total = usage.input_tokens + written + cached;
    console.log("Stock", answer, "Input", total, "Written", written, "Cached", cached);
}
```
```
url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/apps/anthropic/v1/messages"
stock=$(for i in {1..120}; do
  printf 'Item A%03d has %d units in stock.\n' "$i" "$((i * 3))"
done)

for question in \
  "How many units of A037 are in stock? Reply with a number only." \
  "How many units of A038 are in stock? Reply with a number only."
do
  jq -n --arg stock "$stock" --arg question "$question" '{
    model: "qwen4-max",
    max_tokens: 2048,
    system: [{
      type: "text",
      text: $stock,
      cache_control: {type: "ephemeral"}
    }],
    messages: [{role: "user", content: $question}]
  }' | curl -fsS "$url" \
    -H "x-api-key: $DASHSCOPE_API_KEY" \
    -H "anthropic-version: 2023-06-01" \
    -H "Content-Type: application/json" \
    -d @- | jq -r '
      .usage as $u |
      [.content[] | select(.type == "text") | .text] | join("") as $answer |
      ($u.cache_creation_input_tokens // 0) as $written |
      ($u.cache_read_input_tokens // 0) as $cached |
      ($u.input_tokens + $written + $cached) as $total |
      "Stock \($answer) Input \($total) Written \($written) Cached \($cached)"'
done
```
**Sample output**
```
Stock 111 Input 1808 Written 1779 Cached 0
Stock 114 Input 1808 Written 0 Cached 1779
```
The first request wrote 1,779 tokens. The second reused all of them. In the second response, `usage.input_tokens` is 29 because it counts only standard input tokens.
Add the tokens written (`usage.cache_creation_input_tokens`) and the tokens read (`usage.cache_read_input_tokens`) to get the total input of `29 + 0 + 1,779 = 1,808` tokens.

### Models that support explicit caching
Only some of these models support [manual breakpoints](/help/en/model-studio/context-cache#e6a07a16d4o9z) in the Responses API.

| Model family | Model ID |
| --- | --- |
| Qwen Max | qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-06-08, qwen3.7-max-2026-05-20 |
| Qwen Plus | qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen3.6-plus, qwen3.5-plus, qwen3.5-plus-2026-04-20, qwen-plus |
| Qwen Flash | qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen3.6-flash, qwen3.5-flash, qwen-flash |
| Qwen Coder | qwen3-coder-flash |
| Qwen Doc | qwen-doc-turbo |
| Qwen Open-source | qwen4-35b-a3b, qwen3.8-27b, qwen3.8-2.4t-a95b |
| Kimi | kimi-k3.1-pro, kimi-k3, kimi-k2.7-code, kimi-k2.6, kimi-k2.5 |
| GLM | glm-5.1 |
| Macaron (MindLab) | [mindlab/macaron-v1.1-venti-ultra](/help/en/model-studio/macaron-v1-1-venti-ultra-by-mindlab#mindlab_intl_price_h), [mindlab/macaron-v1.1-venti-max](/help/en/model-studio/macaron-v1-1-venti-max-by-mindlab#mindlab_intl_price_h), [mindlab/macaron-v1.1-venti-pro](/help/en/model-studio/macaron-v1-1-venti-pro-by-mindlab#mindlab_intl_price_h), [mindlab/macaron-v1.1-coding-venti](/help/en/model-studio/macaron-v1-1-coding-venti-by-mindlab#mindlab_intl_price_h), [mindlab/macaron-v1.1-venti](/help/en/model-studio/macaron-v1-1-venti-by-mindlab#mindlab_intl_price_h), [mindlab/macaron-v1-tall](/help/en/model-studio/macaron-v1-tall-by-mindlab#mindlab_intl_price_h) |

### Explicit caching scope and limits
The cached prefix runs from the start of the input through the end of the marked block. After the service writes the cache entry, you can reuse it until it expires. Use the same account and model, and keep the prefix and breakpoint identical. Questions after the last breakpoint are billed as standard input.

| Item | Details |
| --- | --- |
| Messages | You can cache system instructions, user-provided material, previous replies, and tool results. |
| Images and files | Both the model and the API must support the input type and the cache marker. |
| Tool definitions | You can cache tool definitions only together with the system message. |
| Minimum prefix length | **1,024 tokens** from the start of the input to each breakpoint. |
| Breakpoints per request | Up to **4**, including [automatic breakpoints](/help/en/model-studio/explicit-cache-qwen4#auto). Only the last 4 valid breakpoints take effect. |
| Breakpoint markers | For `prompt_cache_breakpoint`, `mode` must be `explicit`. For `cache_control`, `type` must be `ephemeral`. |
| Lookback window | The service checks up to **20 `content` blocks** before each breakpoint. If you add many blocks, keep a breakpoint at the end of the original prefix. |

### Set cache breakpoints and expiration
To set a breakpoint manually, mark the last content block you want to reuse. Send the full material with each request, keep the breakpoint in the same position, and change only the question that follows.
- In the **Responses API**, only qwen4-max, qwen4-35b-a3b, kimi-k3.1-pro, and kimi-k3 support manual breakpoints. Set `"prompt_cache_options": {"mode": "explicit"}` at the top level of the request body and `"prompt_cache_breakpoint": {"mode": "explicit"}` on the content block.
- With **DashScope or the Anthropic-compatible API**, set `"cache_control": {"type": "ephemeral"}` on the content block. In DashScope, pass the message’s `content` as an array of blocks. See [Explicit caching examples](/help/en/model-studio/context-cache#7fc35587e9byq).
To cache an **image or file**, set the breakpoint on the image or file block. Keep the content and order of all blocks up to and including that block unchanged. In the Responses API, use the `input_file` block for files.
Set a cache breakpoint on an image
Set a breakpoint on the **image block** in both requests. Ask which animal is in the image, then ask about its markings. Each question follows the breakpoint and is billed as standard input.
The prefix **up to and including the image** must contain at least **1,024 tokens**. The question after the breakpoint doesn’t count toward the minimum. If the prefix is too short, place shared content such as classification rules before the image.

#### Responses API
Set `prompt_cache_breakpoint` on the `input_image` block and put the question in the next `input_text` block. Use `extra_body` to pass `prompt_cache_options` at the top level of the request body.
```
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)

image = {
    "type": "input_image",
    "image_url": "https://dashscope.oss-cn-beijing.aliyuncs.com/images/tiger.png",
    "prompt_cache_breakpoint": {"mode": "explicit"},
}
questions = [
    "Name the animal in one word.",
    "Does the animal have stripes or spots? Reply with just one word.",
]

for question in questions:
    response = client.responses.create(
        model="qwen4-max",
        input=[{
            "role": "user",
            "content": [image, {"type": "input_text", "text": question}],
        }],
        extra_body={"prompt_cache_options": {"mode": "explicit"}},
    )
    details = response.usage.input_tokens_details
    print(response.output_text, "Written", details.cache_write_tokens,
          "Cached", details.cached_tokens)
```
In this example, the second request printed `Stripes Written 0 Cached 1078`.
In `usage.input_tokens_details`, `cached_tokens` counts cache reads and `cache_write_tokens` counts cache writes, both in tokens.

#### DashScope
Set `cache_control` on the block that contains `image`.
```
# DashScope Python SDK 2.x
import os
import dashscope

client = dashscope.Client(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    workspace="{WorkspaceId}",
    region="ap-southeast-1",
)

image = {
    "image": "https://dashscope.oss-cn-beijing.aliyuncs.com/images/tiger.png",
    "cache_control": {"type": "ephemeral"},
}
questions = [
    "Name the animal in one word.",
    "Does the animal have stripes or spots? Reply with just one word.",
]

for question in questions:
    response = client.multimodal.chat.create(
        model="qwen4-max",
        messages=[{
            "role": "user",
            "content": [image, {"text": question}],
        }],
    )
    details = getattr(response.usage, "prompt_tokens_details", None) or {}
    print(response.output_text, "Written", details.get("cache_creation_input_tokens", 0),
          "Cached", details.get("cached_tokens", 0))
```
In this example, the second request printed `Stripes Written 0 Cached 1042`. The image accounted for 1,026 of the cached tokens (`usage.image_tokens`).
In `usage.prompt_tokens_details`, `cached_tokens` counts cache reads and `cache_creation_input_tokens` counts cache writes, both in tokens.

#### Anthropic-compatible
Set `cache_control` alongside `source` in the `image` block.
```
import os
from anthropic import Anthropic

client = Anthropic(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/apps/anthropic",
)

image = {
    "type": "image",
    "source": {
        "type": "url",
        "url": "https://dashscope.oss-cn-beijing.aliyuncs.com/images/tiger.png",
    },
    "cache_control": {"type": "ephemeral"},
}
questions = [
    "Name the animal in one word.",
    "Does the animal have stripes or spots? Reply with just one word.",
]

for question in questions:
    response = client.messages.create(
        model="qwen4-max",
        max_tokens=2048,
        messages=[{
            "role": "user",
            "content": [image, {"type": "text", "text": question}],
        }],
    )
    answer = "".join(item.text for item in response.content if item.type == "text")
    usage = response.usage
    print(answer, "Written", usage.cache_creation_input_tokens,
          "Cached", usage.cache_read_input_tokens)
```
In this example, the second request printed `Stripes Written 0 Cached 1042`.
In `usage`, `cache_read_input_tokens` counts cache reads and `cache_creation_input_tokens` counts cache writes, both in tokens.
How do I reuse a cached prefix when I append more data?
When you append data, the service looks back up to [20 content blocks](/help/en/model-studio/context-cache#3ac7cbab7fzz0) from the new breakpoint for the longest matching cached prefix.
To look up shipping rates with the Responses API, set a breakpoint at the end of rate sheet A. For the second request, keep sheet A unchanged, append sheet B, and move the breakpoint to the end of sheet B.
```
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)

def rates(start, end):
    return "\n".join(f"Route R{i:03d} costs CNY {2 * i + 80}." for i in range(start, end + 1))

def query(tables, route):
    content = [{"type": "input_text", "text": table} for table in tables]
    content[-1]["prompt_cache_breakpoint"] = {"mode": "explicit"}
    content.append({"type": "input_text", "text": f"How much does {route} cost in CNY? Reply with a number only."})
    response = client.responses.create(
        model="qwen4-max",
        input=[{"role": "user", "content": content}],
        extra_body={"prompt_cache_options": {"mode": "explicit"}},
    )
    details = response.usage.input_tokens_details
    written = details.cache_write_tokens
    cached = details.cached_tokens
    regular = response.usage.input_tokens - written - cached
    print("Cost", response.output_text, "Written", written, "Cached", cached, "Regular", regular)

table_a = rates(1, 120)
table_b = "\n" + rates(121, 150)
query([table_a], "R025")
query([table_a, table_b], "R139")
```
```
import OpenAI from "openai";

const client = new OpenAI({
    apiKey: process.env.DASHSCOPE_API_KEY,
    baseURL: "https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
});

function rates(start, end) {
    return Array.from({ length: end - start + 1 }, (_, i) => {
        const n = start + i;
        const id = String(n).padStart(3, "0");
        return "Route R" + id + " costs CNY " + (2 * n + 80) + ".";
    }).join("\n");
}

async function query(tables, route) {
    const content = tables.map(text => ({ type: "input_text", text }));
    content.at(-1).prompt_cache_breakpoint = { mode: "explicit" };
    const question = "How much does " + route + " cost in CNY? Reply with a number only.";
    content.push({ type: "input_text", text: question });
    const response = await client.responses.create({
        model: "qwen4-max",
        input: [{ role: "user", content }],
        prompt_cache_options: { mode: "explicit" },
    });
    const details = response.usage.input_tokens_details;
    const written = details.cache_write_tokens;
    const cached = details.cached_tokens;
    const regular = response.usage.input_tokens - written - cached;
    console.log("Cost", response.output_text, "Written", written,
        "Cached", cached, "Regular", regular);
}

const tableA = rates(1, 120);
const tableB = "\n" + rates(121, 150);
await query([tableA], "R025");
await query([tableA, tableB], "R139");
```
**Sample output**
```
Cost 130 Written 1722 Cached 0 Regular 24
Cost 358 Written 420 Cached 1722 Regular 24
```
The second request reused 1,722 tokens from sheet A and wrote only the 420 new tokens. **The 1,024-token minimum applies to the entire prefix**, so sheet B can be shorter. The [standard input rate](/help/en/model-studio/context-cache#904e3da8aatwp) applies to the question after the breakpoint.
Moving the breakpoint doesn’t renew the cache entry for sheet A. To reuse sheet A separately and renew its entry, keep the breakpoint on sheet A and add another at the end of sheet B.

#### Use multiple cache breakpoints
Set separate breakpoints for content that changes at different rates. **Each prefix must contain at least 1,024 tokens**, counted from the start of the input to its breakpoint.
- Mark the end of the system instructions to reuse them even when the retrieved documents change.
- Mark the end of the retrieved documents to reuse both the instructions and the documents for follow-up questions.
- To reuse conversation history, add a breakpoint at the end of the previous turns. Put the current question last.

#### Set the time to live (TTL)
The default time to live (TTL) for explicit cache entries is 5 minutes (`5m`). If you keep the original breakpoint, a hit automatically [renews the entry](/help/en/model-studio/explicit-cache-qwen4#ttl-rules).
You can set a 1-hour TTL (`1h`) for qwen4-max, qwen4-35b-a3b, kimi-k3.1-pro, and kimi-k3.
- For session caching or manual breakpoints in the **Responses API**, add `"ttl": "1h"` to the top-level `prompt_cache_options` object. With the [OpenAI Python SDK](/help/en/model-studio/install-sdk), pass `prompt_cache_options` through `extra_body`.
- For **DashScope or the Anthropic-compatible API**, add `"ttl": "1h"` to the `cache_control` object on the content block.
If you upgrade from `5m` to `1h`, the [1-hour cache write rate](/help/en/model-studio/explicit-cache-qwen4#billing) applies to the upgraded tokens. See the [billing example](/help/en/model-studio/context-cache#904e3da8aatwp).

#### Cache tool definitions
For function calling, set a breakpoint at the end of the system message to cache both the tool definitions and the system message. The service ignores `cache_control` inside `tools`, so you cannot use it to cache the definitions separately.
The service serializes tool definitions as JSON for prefix matching. Reuse the same `tools` array when possible. Keep the tool order, field order, and structure consistent, including empty and optional fields.
Reuse a weather tool definition
Ask the Responses API about the weather in two cities. Change only the city, keeping the tool definitions and system message the same. The city codes in the system message bring the prefix above the 1,024-token minimum. The example doesn’t run the weather lookup.
```
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)

# Reuse the same tool definitions and city codes in both requests.
tools = [{
    "type": "function",
    "name": "get_weather",
    "description": "Get the weather in a city.",
    "parameters": {
        "type": "object",
        "properties": {"city": {"type": "string"}},
        "required": ["city"],
    },
}]
codes = "\n".join(f"City code C{i:03d} maps to service area {i}." for i in range(1, 101))
questions = ["What is the weather in Beijing?", "What is the weather in Shanghai?"]

for question in questions:
    response = client.responses.create(
        model="qwen4-max",
        tools=tools,
        input=[
            {"role": "system", "content": [{
                "type": "input_text",
                "text": codes,
                "prompt_cache_breakpoint": {"mode": "explicit"},
            }]},
            {"role": "user", "content": question},
        ],
        extra_body={"prompt_cache_options": {"mode": "explicit"}},
    )
    details = response.usage.input_tokens_details
    names = [item.name for item in response.output if item.type == "function_call"]
    print("Tools", names, "Input", response.usage.input_tokens,
          "Written", details.cache_write_tokens, "Cached", details.cached_tokens)
```
```
import OpenAI from "openai";

const client = new OpenAI({
    apiKey: process.env.DASHSCOPE_API_KEY,
    baseURL: "https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
});

const tools = [{
    type: "function",
    name: "get_weather",
    description: "Get the weather in a city.",
    parameters: {
        type: "object",
        properties: { city: { type: "string" } },
        required: ["city"],
    },
}];
const codes = Array.from({ length: 100 }, (_, i) => {
    const id = String(i + 1).padStart(3, "0");
    return "City code C" + id + " maps to service area " + (i + 1) + ".";
}).join("\n");
const questions = [
    "What is the weather in Beijing?",
    "What is the weather in Shanghai?"
];

for (const question of questions) {
    const response = await client.responses.create({
        model: "qwen4-max",
        tools,
        input: [
            { role: "system", content: [{
                type: "input_text",
                text: codes,
                prompt_cache_breakpoint: { mode: "explicit" },
            }] },
            { role: "user", content: question },
        ],
        prompt_cache_options: { mode: "explicit" },
    });
    const details = response.usage.input_tokens_details;
    const names = response.output.filter(item => item.type === "function_call")
        .map(item => item.name);
    console.log("Tools", names, "Input", response.usage.input_tokens,
        "Written", details.cache_write_tokens, "Cached", details.cached_tokens);
}
```
**Sample output**
```
Tools ['get_weather'] Input 1701 Written 1683 Cached 0
Tools ['get_weather'] Input 1701 Written 0 Cached 1683
```
The second request reused 1,683 tokens from the tool definitions and system message.

#### Breakpoint placement for parallel tool calls
To reuse just the tool definitions and system message, keep the breakpoint at the end of the system message. Moving it past many tool results can put the original prefix outside the [20-block lookback window](/help/en/model-studio/context-cache#3ac7cbab7fzz0).
To [return tool results with the Responses API](/help/en/model-studio/qwen-function-calling#e819c10e32nge), append the complete `response.output` to the conversation history. Then append one `function_call_output` per `function_call`. Use `call_id` to match each result to its call.

### Explicit cache billing
A request can read existing entries and write new tokens. Each input token incurs only one of the following charges. Output billing stays the same.

| Input portion | Tokens to count | Unit price |
| --- | --- | --- |
| Cache reads | Tokens read from an existing entry, excluding TTL upgrades | Explicit cache read price |
| Cache writes | Newly cached tokens, including additions to an existing prefix and tokens whose TTL increases from 5 minutes to 1 hour | Explicit cache write price for the selected TTL |
| Standard input | Tokens neither read nor written, such as the question after the breakpoint | Standard input price |
In Singapore (International deployment), a 5-minute cache write in thinking mode costs USD 4 per million tokens for [mindlab/macaron-v1.1-venti-max](/help/en/model-studio/macaron-v1-1-venti-max-by-mindlab#mindlab_intl_price_h) and [mindlab/macaron-v1.1-venti-ultra](/help/en/model-studio/macaron-v1-1-venti-ultra-by-mindlab#mindlab_intl_price_h).
For example, look up shipping rates with the Responses API. Send rate sheet A in the first request. In each subsequent request, send sheet A followed by sheet B. Put the breakpoint at the end of the last sheet and the question after it. Each follow-up arrives before the cache expires. The table shows token counts.

| Request | Total input | Read | Write | Standard input |
| --- | --- | --- | --- | --- |
| Submit sheet A (5m) | 1,746 | 0 | 1,722 | 24 |
| Append sheet B (5m) | 2,166 | 1,722 | 420 | 24 |
| Change the TTL to 1h for both sheets | 2,166 | 0 | 2,142 | 24 |
| Query both sheets again with a TTL of 5m | 2,166 | 2,142 | 0 | 24 |
The second request has 2,166 input tokens (`usage.input_tokens`). Subtract the reads (`cached_tokens`) and writes (`cache_write_tokens`) in `usage.input_tokens_details` to get `2,166 − 1,722 − 420 = 24` standard input tokens. The formula uses rates per million tokens.
`Input cost = (1,722 × read rate + 420 × 5-minute write rate + 24 × standard input rate) / 1,000,000`
- The **third request** extends the TTL from 5 minutes to 1 hour. All 2,142 cached tokens are billed as 1-hour writes.
- The **fourth request** specifies 5 minutes, but the 1-hour entry is still valid. Those 2,142 tokens are billed only as reads.
Moving a breakpoint can result in fewer reads than the length of the original prefix. Use the [usage fields for your API](/help/en/model-studio/context-cache#b728b718d5dxf) to calculate the actual counts.

## Implicit cache
[Models that support implicit caching](/help/en/model-studio/context-cache#3a87ca9564291) automatically match content at the start of each request. You don’t need to set a breakpoint. Meeting the minimum prefix length doesn’t guarantee a hit.

### Implicit caching examples
Send the **full inventory list** in two independent requests. Change only the product ID in the question at the end. A **Cached** count above 0 on the second line confirms a cache hit.
Set `DASHSCOPE_API_KEY` to your [API key](https://modelstudio.console.alibabacloud.com/ap-southeast-1/model/settings/api-key) for Singapore. Replace `{WorkspaceId}` with your [workspace ID](https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/workspace). The curl examples also require Bash and jq.

#### Responses API
Omit the `x-dashscope-session-cache` header and `prompt_cache_options`. On models that support [automatic breakpoints](/help/en/model-studio/explicit-cache-qwen4#auto), setting `prompt_cache_options.mode` to `implicit` enables automatic breakpoints and incurs **explicit cache charges**.
```
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)

# Generate an inventory list with more than 1,024 tokens.
stock = "\n".join(f"Item A{i:03d} has {i * 3} units in stock." for i in range(1, 121))
questions = [
    "How many units of A037 are in stock? Reply with a number only.",
    "How many units of A038 are in stock? Reply with a number only.",
]

for question in questions:
    response = client.responses.create(
        model="qwen4-max",
        input=stock + "\n" + question,
    )
    details = response.usage.input_tokens_details
    print("Stock", response.output_text, "Input", response.usage.input_tokens,
          "Cached", details.cached_tokens)
```
```
import OpenAI from "openai";

const client = new OpenAI({
    apiKey: process.env.DASHSCOPE_API_KEY,
    baseURL: "https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
});

const stock = Array.from({ length: 120 }, (_, i) => {
    const id = String(i + 1).padStart(3, "0");
    return "Item A" + id + " has " + (i + 1) * 3 + " units in stock.";
}).join("\n");

const questions = [
    "How many units of A037 are in stock? Reply with a number only.",
    "How many units of A038 are in stock? Reply with a number only.",
];

for (const question of questions) {
    const response = await client.responses.create({
        model: "qwen4-max",
        input: stock + "\n" + question,
    });
    const details = response.usage.input_tokens_details;
    console.log("Stock", response.output_text, "Input", response.usage.input_tokens,
        "Cached", details.cached_tokens);
}
```
```
url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/responses"
stock=$(for i in {1..120}; do
  printf 'Item A%03d has %d units in stock.\n' "$i" "$((i * 3))"
done)

for question in \
  "How many units of A037 are in stock? Reply with a number only." \
  "How many units of A038 are in stock? Reply with a number only."
do
  jq -n --arg stock "$stock" --arg question "$question" '{
    model: "qwen4-max",
    input: ($stock + "\n" + $question)
  }' | curl -fsS "$url" \
    -H "Authorization: Bearer $DASHSCOPE_API_KEY" \
    -H "Content-Type: application/json" \
    -d @- | jq -r '
      .usage as $u |
      .output[].content[]? | select(.type == "output_text") |
      "Stock \(.text) Input \($u.input_tokens) " +
      "Cached \($u.input_tokens_details.cached_tokens)"'
done
```
**Sample output**
```
Stock 111 Input 1840 Cached 0
Stock 114 Input 1840 Cached 1792
```

#### DashScope
```
# DashScope Python SDK 2.x
import os
import dashscope

client = dashscope.Client(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    workspace="{WorkspaceId}",
    region="ap-southeast-1",
)

stock = "\n".join(f"Item A{i:03d} has {i * 3} units in stock." for i in range(1, 121))
questions = [
    "How many units of A037 are in stock? Reply with a number only.",
    "How many units of A038 are in stock? Reply with a number only.",
]

for question in questions:
    response = client.multimodal.chat.create(
        model="qwen4-max",
        messages=[
            {"role": "system", "content": [{"text": stock}]},
            {"role": "user", "content": [{"text": question}]},
        ],
    )
    usage = response.usage
    details = getattr(usage, "prompt_tokens_details", None) or {}
    print("Stock", response.output_text, "Input", usage.input_tokens,
          "Cached", details.get("cached_tokens", 0))
```
```
// Main.java (DashScope Java SDK 3.x)
import com.alibaba.dashscope.DashScopeClient;
import com.alibaba.dashscope.types.multimodal.ContentPart;
import com.alibaba.dashscope.types.multimodal.MultimodalChatCreateParams;
import com.alibaba.dashscope.types.multimodal.MultimodalMessage;
import java.util.List;
import java.util.Map;
import java.util.StringJoiner;

public class Main {
    public static void main(String[] args) {
        StringJoiner stock = new StringJoiner("\n");
        for (int i = 1; i <= 120; i++) {
            stock.add("Item A%03d has %d units in stock.".formatted(i, i * 3));
        }
        var system = MultimodalMessage.system(List.of(ContentPart.text(stock.toString())));
        var questions = List.of(
                "How many units of A037 are in stock? Reply with a number only.",
                "How many units of A038 are in stock? Reply with a number only.");

        try (var client = DashScopeClient.builder()
                .apiKey(System.getenv("DASHSCOPE_API_KEY"))
                .workspace("{WorkspaceId}")
                .region("ap-southeast-1")
                .build()) {
            for (String question : questions) {
                var user = MultimodalMessage.user(List.of(ContentPart.text(question)));
                var response = client.multimodal().chat().create(
                        MultimodalChatCreateParams.builder()
                                .model("qwen4-max")
                                .messages(List.of(system, user))
                                .build());
                var usage = response.getUsage();
                var details = (Map<?, ?>) usage.getExtra().get("prompt_tokens_details");
                var cached = details == null ? null : details.get("cached_tokens");
                System.out.printf("Stock %s Input %d Cached %s%n", response.outputText(),
                        usage.getInputTokens(), cached == null ? 0 : cached);
            }
        }
    }
}
```
```
url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
stock=$(for i in {1..120}; do
  printf 'Item A%03d has %d units in stock.\n' "$i" "$((i * 3))"
done)

for question in \
  "How many units of A037 are in stock? Reply with a number only." \
  "How many units of A038 are in stock? Reply with a number only."
do
  jq -n --arg stock "$stock" --arg question "$question" '{
    model: "qwen4-max",
    input: {messages: [
      {role: "system", content: [{text: $stock}]},
      {role: "user", content: [{text: $question}]}
    ]}
  }' | curl -fsS "$url" \
    -H "Authorization: Bearer $DASHSCOPE_API_KEY" \
    -H "Content-Type: application/json" \
    -d @- | jq -r '
      .usage as $u |
      .output.choices[0].message.content[0].text as $answer |
      ($u.prompt_tokens_details.cached_tokens // 0) as $cached |
      "Stock \($answer) Input \($u.input_tokens) Cached \($cached)"'
done
```
**Sample output**
```
Stock 111 Input 1808 Cached 0
Stock 114 Input 1808 Cached 1536
```

#### Anthropic-compatible
```
import os
from anthropic import Anthropic

client = Anthropic(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/apps/anthropic",
)

stock = "\n".join(f"Item A{i:03d} has {i * 3} units in stock." for i in range(1, 121))
questions = [
    "How many units of A037 are in stock? Reply with a number only.",
    "How many units of A038 are in stock? Reply with a number only.",
]

for question in questions:
    response = client.messages.create(
        model="qwen4-max",
        max_tokens=2048,
        system=stock,
        messages=[{"role": "user", "content": question}],
    )
    usage = response.usage
    answer = "".join(block.text for block in response.content if block.type == "text")
    cached = usage.cache_read_input_tokens or 0
    print("Stock", answer, "Input", usage.input_tokens + cached, "Cached", cached)
```
```
import Anthropic from "@anthropic-ai/sdk";

const client = new Anthropic({
    apiKey: process.env.DASHSCOPE_API_KEY,
    baseURL: "https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/apps/anthropic",
});

const stock = Array.from({ length: 120 }, (_, i) => {
    const id = String(i + 1).padStart(3, "0");
    return "Item A" + id + " has " + (i + 1) * 3 + " units in stock.";
}).join("\n");

const questions = [
    "How many units of A037 are in stock? Reply with a number only.",
    "How many units of A038 are in stock? Reply with a number only.",
];

for (const question of questions) {
    const response = await client.messages.create({
        model: "qwen4-max",
        max_tokens: 2048,
        system: stock,
        messages: [{ role: "user", content: question }],
    });
    const usage = response.usage;
    const answer = response.content.filter(block => block.type === "text")
        .map(block => block.text).join("");
    const cached = usage.cache_read_input_tokens ?? 0;
    console.log("Stock", answer, "Input", usage.input_tokens + cached, "Cached", cached);
}
```
```
url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/apps/anthropic/v1/messages"
stock=$(for i in {1..120}; do
  printf 'Item A%03d has %d units in stock.\n' "$i" "$((i * 3))"
done)

for question in \
  "How many units of A037 are in stock? Reply with a number only." \
  "How many units of A038 are in stock? Reply with a number only."
do
  jq -n --arg stock "$stock" --arg question "$question" '{
    model: "qwen4-max",
    max_tokens: 2048,
    system: $stock,
    messages: [{role: "user", content: $question}]
  }' | curl -fsS "$url" \
    -H "x-api-key: $DASHSCOPE_API_KEY" \
    -H "anthropic-version: 2023-06-01" \
    -H "Content-Type: application/json" \
    -d @- | jq -r '
      .usage as $u |
      [.content[] | select(.type == "text") | .text] | join("") as $answer |
      ($u.cache_read_input_tokens // 0) as $cached |
      "Stock \($answer) Input \($u.input_tokens + $cached) Cached \($cached)"'
done
```
**Sample output**
```
Stock 111 Input 1808 Cached 0
Stock 114 Input 1808 Cached 1536
```

### Models that support implicit caching

| Model family | Model ID |
| --- | --- |
| Qwen Max | qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-06-08, qwen3.7-max-2026-05-20, qwen-max |
| Qwen Plus | qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen-plus |
| Qwen Flash | qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen-flash |
| Qwen Coder | qwen3-coder-flash |
| Qwen Character | qwen-flash-character, qwen-plus-character, qwen-plus-character-ja |
| [Qwen Omni](/help/en/model-studio/model-pricing#ea2cc071fdn3e) | qwen3.8-omni-flash |
| Qwen Open-source | qwen4-35b-a3b, qwen3.8-27b, qwen3.8-2.4t-a95b |
| DeepSeek | deepseek-v4.1-flash, deepseek-v4.1-flash-1214, deepseek-v4.1-flash-1017, deepseek-v4-pro, deepseek-v4-pro-0813, deepseek-v4-flash-0731 |
| Kimi | kimi-k3.1-pro, kimi-k3.1-pro-prime, kimi-k3, kimi/kimi-k3, kimi-k2.7-code, kimi-k2.6, kimi-k2.5 |
| GLM | glm-5.4, glm-5.3, glm-5.3-prime, ZHIPU/GLM-5.3, glm-5.2, glm-5.2-fast-preview, ZHIPU/GLM-5.2, glm-5.1, glm-5 |
| MiniMax | MiniMax-M2.5 |
| Macaron (MindLab) | [mindlab/macaron-v1.1-venti-ultra](/help/en/model-studio/macaron-v1-1-venti-ultra-by-mindlab#mindlab_intl_price_h), [mindlab/macaron-v1.1-venti-max](/help/en/model-studio/macaron-v1-1-venti-max-by-mindlab#mindlab_intl_price_h), [mindlab/macaron-v1.1-venti-pro](/help/en/model-studio/macaron-v1-1-venti-pro-by-mindlab#mindlab_intl_price_h), [mindlab/macaron-v1.1-coding-venti](/help/en/model-studio/macaron-v1-1-coding-venti-by-mindlab#mindlab_intl_price_h), [mindlab/macaron-v1.1-venti](/help/en/model-studio/macaron-v1-1-venti-by-mindlab#mindlab_intl_price_h), [mindlab/macaron-v1-tall](/help/en/model-studio/macaron-v1-tall-by-mindlab#mindlab_intl_price_h) |

### Implicit caching scope and limits
On a hit, the model reuses the computation for the shared prefix and processes only the remaining input. On a miss, it processes the full input, and the service can cache the prefix for later requests.

| Deployment | Minimum shared prefix |
| --- | --- |
| Models deployed by Model Studio | 1,024 tokens |
| GLM models deployed by Zhipu (model IDs starting with `ZHIPU/`) | 512 tokens |
Even if the prefix is long enough, a cache entry may still be pending or may have been evicted. Request scheduling can also affect hits. Check the [cached token count](/help/en/model-studio/context-cache#implicit-cache-example) in the response.

### Improve the implicit cache hit rate
**Put fixed content first and variable content last.**

| Use case | Keep at the start | Change at the end |
| --- | --- | --- |
| Document Q&A | System prompt and full document | Question about the document |
| Code completion | Existing code in the file | Code appended to the file |
| Multi-turn conversation | Conversation history in its original order | Previous reply and next question |
| Role-playing or few-shot prompting | Role, output format, and examples | Task-specific input, such as a product to promote |
| Reuse an image or video | Image or video | Question, such as a request for a summary or event timestamps |
| Analyze different images or videos | Question | Image or video for this request |
A short question alone rarely meets the [minimum prefix length](/help/en/model-studio/context-cache#cf508f91cc3x4). If you use the same instructions, classification rules, or examples for different images or videos, put them before the image or video.
Ask multiple questions about one image
Ask the model to identify the animal in an image, then ask about its coat pattern. **Put the same image before each question.** Omit all cache settings.

#### Responses API
```
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)

image = {
    "type": "input_image",
    "image_url": "https://dashscope.oss-cn-beijing.aliyuncs.com/images/tiger.png",
}
questions = [
    "Name the animal in one word.",
    "Does the animal have stripes or spots? Reply with just one word.",
]

for question in questions:
    response = client.responses.create(
        model="qwen4-max",
        input=[{
            "role": "user",
            "content": [image, {"type": "input_text", "text": question}],
        }],
    )
    details = response.usage.input_tokens_details
    print(response.output_text, "Cached", details.cached_tokens)
```
In this example, the second request printed `Stripes Cached 1024`. Of the 1,098 input tokens, 1,024 came from the cache (`usage.input_tokens_details.cached_tokens`). The standard input rate applies to the remaining 74.
View an excerpt from the second response
```
{
  "usage": {
    "input_tokens": 1098,
    "input_tokens_details": {
      "cached_tokens": 1024,
      "cache_write_tokens": 0
    },
    "output_tokens": 28,
    "output_tokens_details": {"reasoning_tokens": 24},
    "total_tokens": 1126
  },
  "object": "response",
  "model": "qwen4-max",
  "status": "completed",
  "output": [{
    "type": "message",
    "role": "assistant",
    "content": [{"type": "output_text", "text": "Stripes"}]
  }]
}
```

#### DashScope
```
# DashScope Python SDK 2.x
import os
import dashscope

client = dashscope.Client(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    workspace="{WorkspaceId}",
    region="ap-southeast-1",
)

image = {
    "image": "https://dashscope.oss-cn-beijing.aliyuncs.com/images/tiger.png",
}
questions = [
    "Name the animal in one word.",
    "Does the animal have stripes or spots? Reply with just one word.",
]

for question in questions:
    response = client.multimodal.chat.create(
        model="qwen4-max",
        messages=[{
            "role": "user",
            "content": [image, {"text": question}],
        }],
    )
    details = getattr(response.usage, "prompt_tokens_details", None) or {}
    print(response.output_text, "Cached", details.get("cached_tokens", 0))
```
In this example, the second request printed `Stripes Cached 1024`. Of the 1,062 input tokens, 1,024 came from the cache (`usage.prompt_tokens_details.cached_tokens`). The standard input rate applies to the remaining 38.
View an excerpt from the second response
```
{
  "usage": {
    "input_tokens": 1062,
    "output_tokens": 23,
    "total_tokens": 1085,
    "input_tokens_details": {"text_tokens": 36, "image_tokens": 1026},
    "output_tokens_details": {"reasoning_tokens": 19},
    "image_tokens": 1026,
    "prompt_tokens_details": {
      "cached_tokens": 1024
    }
  },
  "request_id": "...",
  "output": {
    "choices": [{
      "finish_reason": "stop",
      "message": {
        "role": "assistant",
        "content": [{"text": "Stripes"}],
        "reasoning_content": "..."
      },
      "index": 0
    }]
  }
}
```

#### Anthropic-compatible
```
import os
from anthropic import Anthropic

client = Anthropic(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/apps/anthropic",
)

image = {
    "type": "image",
    "source": {
        "type": "url",
        "url": "https://dashscope.oss-cn-beijing.aliyuncs.com/images/tiger.png",
    },
}
questions = [
    "Name the animal in one word.",
    "Does the animal have stripes or spots? Reply with just one word.",
]

for question in questions:
    response = client.messages.create(
        model="qwen4-max",
        max_tokens=2048,
        messages=[{
            "role": "user",
            "content": [image, {"type": "text", "text": question}],
        }],
    )
    answer = "".join(item.text for item in response.content if item.type == "text")
    usage = response.usage
    print(answer, "Cached", usage.cache_read_input_tokens)
```
In this example, the second request printed `Stripes Cached 1024`. Both `usage.cache_read_input_tokens` and `usage.prompt_tokens_details.cached_tokens` report the same 1,024 cached tokens. Count them once. `usage.input_tokens` counts only the 38 standard input tokens, for a total of `38 + 1,024 = 1,062` input tokens.
View an excerpt from the second response
```
{
  "usage": {
    "input_tokens": 38,
    "output_tokens": 37,
    "cache_creation_input_tokens": 0,
    "cache_read_input_tokens": 1024,
    "prompt_tokens_details": {
      "cached_tokens": 1024
    }
  },
  "id": "msg_...",
  "type": "message",
  "role": "assistant",
  "model": "qwen4-max",
  "content": [
    {"type": "thinking", "thinking": "..."},
    {"type": "text", "text": "Stripes"}
  ],
  "stop_reason": "end_turn",
  "stop_sequence": null
}
```
Ask multiple questions about one video
Use DashScope to request a video summary, then a timeline of events. Put `video` before `text` both times and change only the question.
```
# DashScope Python SDK 2.x
import os
import dashscope

client = dashscope.Client(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    workspace="{WorkspaceId}",
    region="ap-southeast-1",
)

video = {
    "video": (
        "https://help-static-aliyun-doc.aliyuncs.com/file-manage-files/"
        "zh-CN/20250328/eepdcq/phase_change_480p.mov"
    ),
}
questions = [
    "Summarize this video in one sentence.",
    "List the main events in a JSON array. "
    "Include start_time, end_time, and event in each item. Return only JSON.",
]

for question in questions:
    response = client.multimodal.chat.create(
        model="qwen4-max",
        messages=[{
            "role": "user",
            "content": [video, {"text": question}],
        }],
    )
    details = getattr(response.usage, "prompt_tokens_details", None) or {}
    print(response.output_text)
    print("Cached", details.get("cached_tokens", 0))
```
In this example, the second request reused 9,472 tokens (`usage.prompt_tokens_details.cached_tokens`).

### Implicit cache billing
Implicit caching has no additional write fee. The [implicit cache read price](https://modelstudio.console.alibabacloud.com/ap-southeast-1/model/market) applies to cached input tokens. The standard input price applies to the rest. Output billing stays the same.
For example, a request reads 1,792 of its 1,840 input tokens from the cache. That leaves 48 standard input tokens. The formula uses rates per million tokens.
`Input cost = (1,792 × implicit cache read price + 48 × standard input price) / 1,000,000`
[OpenAI-compatible Batch requests with file input](/help/en/model-studio/batch-interfaces-compatible-with-openai#fecc98d9514rv) do not receive a cache discount.

## FAQ

### Q: How long does the context cache last?
A: **Explicit cache entries** last 5 minutes by default. Some models let you [set a 1-hour TTL](/help/en/model-studio/context-cache#explicit-cache-ttl). The service automatically clears expired entries.
**Implicit cache entries** have no fixed TTL. The service periodically clears entries that haven’t been used for a long time.
**Note**The TTL applies to API cache entries. It doesn’t control conversation history in the Debugging panel of the Experience Center.
After a cache entry expires, you can still use `previous_response_id` to continue a conversation while the [response ID remains valid](/help/en/model-studio/qwen-api-via-openai-responses#8b91df45f4k58). If you set `store=false` on the previous request, the service does not save that response for later reference.

### Q: How do I disable implicit caching?
A: You can’t turn off implicit caching. Models that support it enable it by default.
Setting `x-dashscope-session-cache` to `disable` turns off session caching only.

### Q: Why did my explicit cache miss?
A: First, check that [the model supports explicit caching](/help/en/model-studio/context-cache#29f4500309mmr). If it supports only implicit caching, neither session caching nor `cache_control` creates an explicit cache entry.
Check the [cache write count](/help/en/model-studio/context-cache#b728b718d5dxf) in the first response. If the prefix through the breakpoint contains fewer than 1,024 tokens, the request can succeed without creating an entry.
If a later request reports zero cache reads, check for these causes.
- The previous request is still in progress. Wait for the model to respond and the cache write to finish before retrying.
- The cache expired. The default TTL is 5 minutes. The service clears expired entries.
- The prefix changed. Check that the system message, tool definitions, and conversation history are identical, including order and whitespace.
- More than 20 `content` blocks separate the breakpoint from the end of the cached prefix. Keep a breakpoint at the end of the original prefix or create a cache entry at the new position.
If you upgrade the TTL from 5 minutes to 1 hour, the upgraded portion counts as a write even on a cache hit. It does not count as a read. See [Renewal rules](/help/en/model-studio/explicit-cache-qwen4#ttl-rules).

### Q: Does an explicit cache hit reset its validity period?
A: A hit at the original breakpoint renews the entry using the TTL of the current request, which defaults to 5 minutes. For sequential requests, if the new expiration time would be earlier, the original expiration time still applies. If you move the breakpoint without keeping the original one, reading the original prefix doesn’t renew its entry. See [Renewal rules](/help/en/model-studio/explicit-cache-qwen4#ttl-rules).

### Q: Can different accounts share an explicit cache?
A: No. Each account has its own cache entries for both explicit and implicit caching.

### Q: Can different models share an explicit cache within the same account?
A: No. Cache data is isolated between models.

### Q: Why doesn't input_tokens in usage equal the sum of cache_creation_input_tokens and cached_tokens ?
A: In DashScope, `input_tokens` also includes standard input, such as the question after the breakpoint. To ensure model output quality, the service appends a small number of tokens (typically 10 or fewer) to your prompt. These tokens appear after the `cache_control` marker. They count toward `input_tokens` but do not count as cache writes or reads.
Each API reports input tokens differently.
- In the Responses API, `usage.input_tokens` includes standard input, cache writes, and cache reads. `input_tokens_details.cached_tokens` counts reads. Some models omit the write count, `input_tokens_details.cache_write_tokens`. See [View cache usage](/help/en/model-studio/explicit-cache-qwen4#usage).
- For DashScope, `usage.input_tokens` includes all three categories. In `usage.prompt_tokens_details`, `cache_creation_input_tokens` counts writes and `cached_tokens` counts reads.
- For the Anthropic-compatible API, `input_tokens` counts standard input only. The separate write and read counts are `cache_creation_input_tokens` and `cache_read_input_tokens`. See [Implicit caching examples](/help/en/model-studio/context-cache#implicit-cache-example).

### Q: How do I track cached tokens by day or week?
A: Use model monitoring for daily counts, or export billing details to calculate daily or weekly totals.
- **Model monitoring:** On the [Model monitoring](https://modelstudio.console.alibabacloud.com/ap-southeast-1/model/telemetry) page in the Model Studio console, open the monitoring details for the target model. Select a time range and view [Cache hit volume](/help/en/model-studio/model-telemetry#h3-md-metrics) (`cache_tokens`). For ranges of up to 1 day, you can view data by minute or hour. For longer ranges, you can view data by day.
- **Billing details:** In the Model Studio console, export billing details for the time range, filter for cache hits (`cache`), and sum the cache hit token counts by day or week. Exclude cache writes from the total. Billing details include only pay-as-you-go charges. For more information, see [Bill query and cost management](/help/en/model-studio/bill-query-and-cost-management#bill-detail-console).