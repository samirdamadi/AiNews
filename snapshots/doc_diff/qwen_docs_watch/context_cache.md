When calling large models, different inference requests may contain overlapping input content (for example, multi-turn conversations or multiple questions about the same book). Context Cache technology can cache the common prefix of these requests, reducing redundant computation during inference. This improves response speed and lowers your usage costs without affecting response quality.
To meet the needs of different scenarios, Context Cache offers two working modes, which you can choose from based on your requirements for convenience, determinism, and cost:
- [Explicit Cache](/help/en/model-studio/context-cache#825f201c5fy6o): a cache mode that requires **explicit enablement**. You need to proactively create a cache for the specified content to achieve deterministic hits within the validity period (5 minutes by default). In addition to Input Token billing, the Tokens used to create the cache are typically billed at 125% of the standard unit price of Input Tokens, and subsequent hits usually only cost 10% of that price. For specific prices, see [How billing works](/help/en/model-studio/context-cache#904e3da8aatwp). For the explicit cache usage of `qwen4-max`, see [Explicit Cache](/help/en/model-studio/explicit-cache-qwen4).
- [Implicit Cache](/help/en/model-studio/context-cache#2317ea09cfxok): this is an automatic mode that requires no additional configuration and cannot be disabled, making it suitable for general scenarios that prioritize convenience. The system **automatically identifies** the **common prefix** of request content and caches it, but the **cache hit ratio is not guaranteed**. For the portion that hits the cache, billing is typically at 20% of the standard unit price of Input Tokens. For specific prices, see [How billing works](/help/en/model-studio/context-cache#7768a4362ailr).

| **Item** | **Explicit Cache** | **Implicit Cache** |
| --- | --- | --- |
| Impact on response quality | No impact | No impact |
| Billing for Tokens used to create the cache | Typically 125% of the Input Token unit price | 100% of the Input Token unit price |
| Billing for Input Tokens that hit the cache | Typically 10% of the Input Token unit price ([For more information, see billing details](/help/en/model-studio/context-cache#904e3da8aatwp)) | Typically 20% of the Input Token unit price ([For more information, see billing details](/help/en/model-studio/context-cache#7768a4362ailr)) |
| Minimum number of Tokens for caching | 1024 | 1024 |
| Cache validity period | 5 minutes by default (reset after a hit); 1 hour optional for kimi-k3.1-pro and kimi-k3 | Not fixed. The system periodically clears cache data that has been unused for a long time |
Although the minimum Token count is the same for both modes, the meaning differs: the explicit cache is created and managed proactively by users, while the implicit cache is created and managed automatically by the system. Reaching 1,024 Tokens only means the hit condition is met and does not guarantee an actual hit.
**Note**Explicit cache and implicit cache are mutually exclusive; a single request can only apply one of the two modes.
**Note**Provisioned throughput (PTU) deployments also support Context Cache. When a cache hit occurs, PTU quota consumption is converted based on the cache discount factor. For more information, see [Provisioned throughput long input and caching](/help/en/model-studio/context-cache).
**Note**The following examples use the Chat Completions, DashScope, and Anthropic compatible APIs. The Responses API has a separate [Session cache](/help/en/model-studio/compatibility-with-openai-responses-api#example-session-cache-title) configuration.

## Explicit Cache
Compared with implicit cache, explicit cache requires explicit creation and incurs the corresponding overhead, but it achieves a higher cache hit ratio and lower access latency.

### Usage
Add the `"cache_control": {"type": "ephemeral"}` marker to messages. The system traces back up to 20 `content` blocks from each `cache_control` marker position and attempts to hit the cache.
> A single request supports adding up to 4 cache markers.
- **Cache miss** The system creates a new cache block from the content between the beginning of the messages array and the `cache_control` marker, with a validity period of 5 minutes. Cache creation occurs after the model responds. You are advised to attempt to hit the cache after the creation request is completed. The content of a cache block must be at least 1024 tokens.
- **Cache hit** The longest matching prefix is selected as the hit cache block, and the validity period of that cache block is reset to 5 minutes.
The following example illustrates how to use it:
- **Send the first request**: Send a system message containing text A of more than 1024 tokens, with a cache marker added:
```
[{"role": "system", "content": [{"type": "text", "text": A, "cache_control": {"type": "ephemeral"}}]}]
```
The system creates the first cache block, referred to as cache block A. 2. **Send the second request:** Send a request with the following structure:
```
[
    {"role": "system", "content": A},
    <Other messages>
    {"role": "user","content": [{"type": "text", "text": B, "cache_control": {"type": "ephemeral"}}]}
]
```
- If "other messages" do not exceed 20, cache block A is hit and its validity period is reset to 5 minutes; meanwhile, the system creates a new cache block based on A, other messages, and B.
- If "other messages" exceed 20, cache block A cannot be hit, and the system still creates a new cache block based on the complete context (A + other messages + B).

### Supported models

#### Singapore
> The following models are all within the international deployment scope.
Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20, qwen3.7-max-2026-06-08
Qwen open-source models: qwen4-35b-a3b, qwen3.8-2.4t-a95b, qwen3.8-27b
Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen3.6-plus, qwen3.5-plus, qwen3.5-plus-2026-04-20, qwen-plus
Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen3.6-flash, qwen3.5-flash, qwen-flash
Qwen Coder: qwen3-coder-flash
Macaron (MindLab deployment): mindlab/macaron-v1-tall, mindlab/macaron-v1.1-venti, mindlab/macaron-v1.1-coding-venti, mindlab/macaron-v1.1-venti-pro, mindlab/macaron-v1.1-venti-max, mindlab/macaron-v1.1-venti-ultra
Kimi:kimi-k3.1-pro, kimi-k3

#### United States (Virginia)
Different service deployment scopes support different models.
- **United States deployment scope:** Qwen Max: qwen4-max, qwen3.8-max, qwen3.7-max Qwen Plus: qwen3.7-plus Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.6-flash Kimi: kimi-k3
- **Global service deployment scope:** Qwen open-source models: qwen4-35b-a3b Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20, qwen3.7-max-2026-06-08 Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen3.6-plus, qwen3.5-plus, qwen-plus Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen3.6-flash, qwen3.5-flash, qwen-flash Qwen Coder: qwen3-coder-flash Kimi:kimi-k3.1-pro, kimi-k3, kimi-k2.5, kimi-k2.7-code GLM:glm-5.1

#### China (Beijing)
Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20, qwen3.7-max-2026-06-08
Qwen open-source models: qwen4-35b-a3b, qwen3.8-2.4t-a95b, qwen3.8-27b
Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen3.6-plus, qwen3.5-plus, qwen3.5-plus-2026-04-20, qwen-plus
Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen3.6-flash, qwen3.5-flash, qwen-flash
Qwen Coder: qwen3-coder-flash
Qwen Doc: qwen-doc-turbo
Kimi:kimi-k3.1-pro, kimi-k3, kimi-k2.6, kimi-k2.5, kimi-k2.7-code
GLM:glm-5.1

#### Germany (Frankfurt)
Different service deployment scopes support different models.
- **Global service deployment scope:** Qwen open-source models: qwen4-35b-a3b Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20, qwen3.7-max-2026-06-08 Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen3.6-plus, qwen3.5-plus, qwen-plus Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen3.6-flash, qwen3.5-flash, qwen-flash Qwen Coder: qwen3-coder-flash Kimi:kimi-k3.1-pro, kimi-k3, kimi-k2.5, kimi-k2.7-code GLM: glm-5.1
- **EU service deployment scope:** Qwen Plus: qwen-plus Qwen Flash: qwen3.8-flash, qwen3.5-flash

#### Hong Kong (China)
Different service deployment scopes support different models.
- **Global service deployment scope:** Qwen open-source models: qwen4-35b-a3b Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20, qwen3.7-max-2026-06-08 Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen3.6-plus Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen3.6-flash Kimi: kimi-k3.1-pro, kimi-k3, kimi-k2.7-code
- **Hong Kong (China) service deployment scope:** Qwen Plus: qwen-plus Qwen Flash: qwen3.8-flash, qwen3.5-flash

#### Japan (Tokyo)
Different service deployment scopes support different models.
- **Japan service deployment scope:** Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26
- **Global service deployment scope:** Qwen open-source models: qwen4-35b-a3b Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20 Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen3.6-plus Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen3.6-flash Kimi:kimi-k3.1-pro, kimi-k3, kimi-k2.5, kimi-k2.7-code GLM:glm-5.1

### QuickStart
The following examples demonstrate the cache block creation and hit mechanisms in the OpenAI-compatible, DashScope, and Anthropic-compatible protocols.

#### OpenAI-compatible
```
from openai import OpenAI
import os

client = OpenAI(
# If the environment variable is not configured, replace the following line with: api_key="sk-xxx"
    api_key=os.getenv("DASHSCOPE_API_KEY"),
# If you use a model in the Beijing region, replace base_url with: https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)

# Simulated code repository content. The minimum cacheable prompt length is 1024 Token
long_text_content = "<Your Code Here>" * 400

# Function that sends the request
def get_completion(user_input):
    messages = [
        {
            "role": "system",
            "content": [
                {
                    "type": "text",
                    "text": long_text_content,
# Place the cache_control mark here. This creates a cache block containing all content from the beginning of the messages array to the current content.
                    "cache_control": {"type": "ephemeral"},
                }
            ],
        },
# The question content differs each time
        {
            "role": "user",
            "content": user_input,
        },
    ]
    completion = client.chat.completions.create(
# Select a model that supports Explicit Cache
        model="qwen3.8-max",
        messages=messages,
    )
    return completion

# First request
first_completion = get_completion("What is the content of this code")
print(f"Cache creation tokens for the first request: {first_completion.usage.prompt_tokens_details.cache_creation_input_tokens}")
print(f"Cache hit tokens for the first request: {first_completion.usage.prompt_tokens_details.cached_tokens}")
print("=" * 20)
# Second request. The code content is identical; only the question has been changed.
second_completion = get_completion("How can this code be optimized")
print(f"Cache creation tokens for the second request: {second_completion.usage.prompt_tokens_details.cache_creation_input_tokens}")
print(f"Cache hit tokens for the second request: {second_completion.usage.prompt_tokens_details.cached_tokens}")
```

#### DashScope
```
import os
import dashscope

# The following is the configuration for the Singapore region. When you make the call, replace {WorkspaceId} with your actual workspace ID. The value of region varies by region.
client = dashscope.Client(
# If the environment variable is not configured, replace the following line with your Alibaba Cloud Model Studio API Key: api_key = "sk-xxx",
# API Keys differ by region. To obtain an API Key, see https://www.alibabacloud.com/help/model-studio/regions
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    workspace="{WorkspaceId}",
    region="ap-southeast-1",
)

# Simulated code repository content. The minimum cacheable prompt length is 1024 Token
long_text_content = "<Your Code Here>" * 400

# Function that sends the request
def get_completion(user_input):
    messages = [
        {
            "role": "system",
            "content": [
                {
                    "type": "text",
                    "text": long_text_content,
# Place the cache_control mark here. This creates a cache block containing all content from the beginning of the messages array to the current content.
                    "cache_control": {"type": "ephemeral"},
                }
            ],
        },
# The question content differs each time
        {
            "role": "user",
            "content": [{"text": user_input}],
        },
    ]
    response = client.multimodal.chat.create(
        model="qwen3.8-max",
        messages=messages,
    )
    return response

# First request
first_completion = get_completion("What is the content of this code")
print(f"Cache creation tokens for the first request: {first_completion.usage.prompt_tokens_details['cache_creation_input_tokens']}")
print(f"Cache hit tokens for the first request: {first_completion.usage.prompt_tokens_details['cached_tokens']}")
print("=" * 20)
# Second request. The code content is identical; only the question has been changed.
second_completion = get_completion("How can this code be optimized")
print(f"Cache creation tokens for the second request: {second_completion.usage.prompt_tokens_details['cache_creation_input_tokens']}")
print(f"Cache hit tokens for the second request: {second_completion.usage.prompt_tokens_details['cached_tokens']}")
```
```
// The minimum Java SDK version is 2.21.6
import com.alibaba.dashscope.aigc.generation.Generation;
import com.alibaba.dashscope.aigc.generation.GenerationParam;
import com.alibaba.dashscope.aigc.generation.GenerationResult;
import com.alibaba.dashscope.common.Message;
import com.alibaba.dashscope.common.MessageContentText;
import com.alibaba.dashscope.common.Role;
import com.alibaba.dashscope.exception.ApiException;
import com.alibaba.dashscope.exception.InputRequiredException;
import com.alibaba.dashscope.exception.NoApiKeyException;

import java.util.Arrays;
import java.util.Collections;

public class Main {
    private static final String MODEL = "qwen3-coder-flash";
// Simulate code repository content (400 repetitions to ensure it exceeds 1024 Token)
    private static final String LONG_TEXT_CONTENT = generateLongText(400);
    private static String generateLongText(int repeatCount) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < repeatCount; i++) {
            sb.append("<Your Code Here>");
        }
        return sb.toString();
    }
    private static GenerationResult getCompletion(String userQuestion)
            throws NoApiKeyException, ApiException, InputRequiredException {
// The following is the URL for the Singapore region. When you make the call, replace WorkspaceId with your actual workspace ID. The URL varies by region.
        Generation gen = new Generation("http", "https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/api/v1");

// Build the system message with cache control
        MessageContentText systemContent = MessageContentText.builder()
                .type("text")
                .text(LONG_TEXT_CONTENT)
                .cacheControl(MessageContentText.CacheControl.builder()
                        .type("ephemeral") // Set the cache type
                        .build())
                .build();

        Message systemMsg = Message.builder()
                .role(Role.SYSTEM.getValue())
                .contents(Collections.singletonList(systemContent))
                .build();
        Message userMsg = Message.builder()
                .role(Role.USER.getValue())
                .content(userQuestion)
                .build();

// Build the request parameters
        GenerationParam param = GenerationParam.builder()
                .model(MODEL)
                .messages(Arrays.asList(systemMsg, userMsg))
                .resultFormat(GenerationParam.ResultFormat.MESSAGE)
                .build();
        return gen.call(param);
    }

    private static void printCacheInfo(GenerationResult result, String requestLabel) {
        System.out.printf("%sCache creation tokens: %d%n", requestLabel, result.getUsage().getPromptTokensDetails().getCacheCreationInputTokens());
        System.out.printf("%sCache hit tokens: %d%n", requestLabel, result.getUsage().getPromptTokensDetails().getCachedTokens());
    }

    public static void main(String[] args) {
        try {
// First request
            GenerationResult firstResult = getCompletion("What is the content of this code");
            printCacheInfo(firstResult, "First request");
System.out.println(new String(new char[20]).replace('\0', '='));            // Second request
            GenerationResult secondResult = getCompletion("How can this code be optimized");
            printCacheInfo(secondResult, "Second request");
        } catch (NoApiKeyException | ApiException | InputRequiredException e) {
            System.err.println("API call failed: " + e.getMessage());
            e.printStackTrace();
        }
    }
}
```

#### Anthropic-compatible
```
import anthropic
import os

api_key = os.getenv("DASHSCOPE_API_KEY")
client = anthropic.Anthropic(
# If the environment variable is not configured, replace the following line with: api_key="sk-xxx"
    api_key=api_key,
# If you use a model in the Beijing region, replace base_url with: https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/apps/anthropic
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/apps/anthropic",
    default_headers={"Authorization": f"Bearer {api_key}"},
)

# Simulated code repository content. The minimum cacheable prompt length is 1024 Token
long_text_content = "<Your Code Here>" * 400

# Function that sends the request
def get_completion(user_input):
    response = client.messages.create(
# Select a model that supports Explicit Cache
        model="qwen3.8-max",
        max_tokens=1024,
        system=[
            {
                "type": "text",
                "text": long_text_content,
# Place the cache_control mark here to create the system text content as a cache block. You can also place it in a message in the messages array.
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[
# The question content differs each time
            {"role": "user", "content": user_input},
        ],
    )
    return response

# First request
first_completion = get_completion("What is the content of this code")
print(f"Cache creation tokens for the first request: {first_completion.usage.cache_creation_input_tokens}")
print(f"Cache hit tokens for the first request: {first_completion.usage.cache_read_input_tokens}")
print("=" * 20)
# Second request. The code content is identical; only the question has been changed.
second_completion = get_completion("How can this code be optimized")
print(f"Cache creation tokens for the second request: {second_completion.usage.cache_creation_input_tokens}")
print(f"Cache hit tokens for the second request: {second_completion.usage.cache_read_input_tokens}")
```
The simulated code repository content enables Explicit Cache by adding the `cache_control` mark. Subsequent question requests targeting this code repository can reuse the cache block without recalculation, delivering faster responses and lower costs than before the cache was created.
```
First request cache creation tokens: 1605
First request cache hit tokens: 0
====================
Second request cache creation tokens: 0
Second request cache hit tokens: 1605
```

### Fine-grained control with multiple cache marks
In complex scenarios, prompts typically consist of multiple parts with different reuse frequencies. Using multiple cache marks enables fine-grained control.
For example, the prompt of an intelligent customer service bot typically includes:
- **System persona:** Highly stable, almost never changes.
- **External knowledge:** Semi-stable, obtained through knowledge base retrieval or tool queries, and may remain unchanged across consecutive conversations.
- **Conversation history:** Grows dynamically.
- **Current question:** Different each time.
If the entire prompt is cached as a whole, any minor change (such as a change in external knowledge) may cause a cache miss.
You can set up to four cache marks in a request to create separate cache blocks for different parts of the prompt, improving the hit ratio and enabling fine-grained control.

### Set the cache validity period (TTL)
The default validity period of Explicit Cache is 5 minutes, reset on each hit. kimi-k3.1-pro and kimi-k3 support setting the validity period to 5 minutes (`5m`) or 1 hour (`1h`), with `5m` as the default. Add the `ttl` field to the `cache_control` mark to set it:
```
{
  "type": "text",
  "text": "<the specified prompt>",
  "cache_control": {"type": "ephemeral", "ttl": "1h"}
}
```
If `ttl` is not set, the default is `5m`. When a cache is hit within its validity period, it is renewed based on the TTL of the current request. For the billing ratios of different TTL values for kimi-k3.1-pro and kimi-k3, see the exception notes in [How billing works](/help/en/model-studio/context-cache#904e3da8aatwp).

### How billing works
Explicit Cache only affects how input tokens are billed. The rules are as follows:
- **Cache creation**: Newly created cache content is billed at 125% of the standard input unit price. If the cache content of a new request contains an existing cache as a prefix, only the newly added portion is billed (that is, the number of new cache tokens minus the number of existing cache tokens). For example: if cache A of 1200 tokens already exists and a new request needs to cache content AB of 1500 tokens, the first 1200 tokens are billed as a cache hit (10% of the standard unit price), and the newly added 300 tokens are billed as cache creation (125% of the standard unit price). The number of tokens used for cache creation can be viewed through the `cache_creation_input_tokens` parameter.
- **Cache hit**: Billed at 10% of the standard input unit price. The number of cache hit tokens can be viewed through the `cached_tokens` parameter.
- **Other tokens**: Tokens that neither hit nor create a cache are billed at the original price.
- **Exceptions**: The Explicit Cache unit prices of the following models do not follow the general ratios above. For specific prices, see the Bailian console. qwen4-max, qwen4-35b-a3b: The Explicit Cache creation and hit prices do not follow the general ratios above. For specific prices, see the Bailian console. qwen3.8-max, qwen3.8-max-0902, qwen3.8-2.4t-a95b: Cache creation is billed at 125% of the standard input unit price, but the cache hit price is not 10% of the standard input unit price. qwen3.8-flash: **The cache creation price is not 125% of the standard input unit price**, and the cache hit price is not 10% of the standard input unit price either; the ratios also vary by region. kimi-k3.1-pro, kimi-k3: The cache validity period can be 5 minutes or 1 hour. Cache hits are billed at 10% of the standard input unit price; cache creation is billed at 100% of the standard input unit price for 5 minutes and 200% for 1 hour. Macaron (MindLab deployment): Cache creation and cache hits for mindlab/macaron-v1-tall, mindlab/macaron-v1.1-venti, mindlab/macaron-v1.1-coding-venti, mindlab/macaron-v1.1-venti-pro, mindlab/macaron-v1.1-venti-max, and mindlab/macaron-v1.1-venti-ultra are all billed at fixed unit prices that do not follow the general ratios above. For specific prices, see the model information pages ([mindlab/macaron-v1-tall](/help/en/model-studio/macaron-v1-tall-by-mindlab), [mindlab/macaron-v1.1-venti](/help/en/model-studio/macaron-v1-1-venti-by-mindlab), [mindlab/macaron-v1.1-coding-venti](/help/en/model-studio/macaron-v1-1-coding-venti-by-mindlab), [mindlab/macaron-v1.1-venti-pro](/help/en/model-studio/macaron-v1-1-venti-pro-by-mindlab), [mindlab/macaron-v1.1-venti-max](/help/en/model-studio/macaron-v1-1-venti-max-by-mindlab), [mindlab/macaron-v1.1-venti-ultra](/help/en/model-studio/macaron-v1-1-venti-ultra-by-mindlab)) or the Bailian console. In Singapore, creating a 5-minute explicit cache in thinking mode costs a fixed USD 4 per million tokens for both mindlab/macaron-v1.1-venti-max and mindlab/macaron-v1.1-venti-ultra. The standard rate of 125% of the input price does not apply.

### Cacheable content
Only the following message types in the `messages` array support adding cache marks:
- System Message **Note**If the request contains the `tools` parameter (Function Calling scenarios), tool definitions participate in cache calculation as part of the system message. Tool definitions do not support independent caching; cache marks added to tool definitions are ignored, and cache marks can only be added to the content of messages.
- User Message For example, when you ask qwen3.8-flash different questions about the same image through the OpenAI-compatible API, you can add `cache_control` to the `image_url` content block and place each question after the image.
- Assistant Message
- Tool Message (that is, the result after a tool is executed)
Taking a system message as an example, you need to change the `content` field to an array and add the `cache_control` field:
```
{
  "role": "system",
  "content": [
    {
      "type": "text",
      "text": "<the specified prompt>",
      "cache_control": {
        "type": "ephemeral"
      }
    }
  ]
}
```
This structure also applies to other message types in the `messages` array.

### Cache limits
- The minimum cacheable prompt length is **1024** tokens.
- The cache uses a backward prefix matching strategy, and the system automatically checks the most recent 20 content blocks. If the content to be matched is more than 20 content blocks away from the message with the `cache_control` mark, the cache cannot be hit.
- Only setting `type` to `ephemeral` is supported. The default cache validity period is 5 minutes; kimi-k3.1-pro and kimi-k3 can set it to 5 minutes (`5m`) or 1 hour (`1h`) through the `ttl` field. For more information, see [Set the cache validity period (TTL)](/help/en/model-studio/context-cache#explicit-cache-ttl).
- A single request supports at most 4 cache marks. If the number of cache marks is greater than 4, only the last four cache marks take effect.

### Improving the Function Calling cache hit ratio
Because tool definitions are serialized into JSON strings for cache calculation, ensure that the tool definitions are exactly the same in every request to avoid cache invalidation. Specifically, note the following:
- **Consistent tool list order**: The order of tools in the tools array must remain consistent;
- **Consistent field order**: The order of JSON fields of the same tool must remain consistent;
- **Consistent field structure**: Do not omit or add fields, even if a field is empty or optional.

### Optimizing message structure in parallel tool call scenarios
In parallel tool call scenarios, the model returns multiple `tool_calls` at once, and you need to execute these tools one by one and return the results. If each tool result is passed in as a separate `tool` message, multiple consecutive messages of the same role each occupy a `content` block position in the message array. When the number of `content` blocks between the content to be matched (such as the cache mark on a system message) and the last `tool` message exceeds 20, the cache will not be hit.
**Optimization**: Before sending a request, merge consecutive `tool` messages of the same role into one message + multiple `content` blocks in advance, reducing the block levels in the message array and lowering the risk of exceeding the 20-block lookback window.
Each tool result is a separate `tool` message, and multiple messages each occupy an independent `content` block position:
```
# After parallel tool calls, return the results one by one (not recommended)
# If there are many tools, consecutive tool messages may push the cache mark beyond the 20-block lookback range
messages.extend([
    {
        "role": "tool",
        "tool_call_id": "call_abc123",
        "content": "Current temperature in Beijing: 25°C, sunny"
    },
    {
        "role": "tool",
        "tool_call_id": "call_def456",
        "content": "Current time: 2024-01-15 14:30:00"
    },
    {
        "role": "tool",
        "tool_call_id": "call_ghi789",
        "content": "1 USD = 7.24 CNY"
    }
])
```
Merge all tool results into one message + multiple `content` blocks, and add the `cache_control` mark to the last `content` block:
```
# After parallel tool calls, merge the results before returning them (recommended)
# Collect all tool results as the content blocks of a single message to reduce the total number of messages
tool_results = []
for tool_call in response.choices[0].message.tool_calls:
# Execute each tool and obtain the returned results
    result = execute_tool(tool_call.function.name, tool_call.function.arguments)
    tool_results.append({
        "type": "text",
        "text": result,
        "tool_call_id": tool_call.id
    })

# Add the cache_control mark to the last content block (a stable position)
if tool_results:
    tool_results[-1]["cache_control"] = {"type": "ephemeral"}

# Merge into a single message and append it to the messages array
messages.append({
    "role": "tool",
    "content": tool_results
})
```
Additional `cache_control` marks can be set at other stable positions in the message array (such as the end of the system message). A single request supports at most 4 marks, and distributing them properly can further improve the cache hit ratio.

### Usage examples
Different questions about a long text
```
from openai import OpenAI
import os

client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
# The following is the URL for the Singapore region. When you make the call, replace WorkspaceId with your actual workspace ID. The URL varies by region.
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)

# Simulated code repository content
long_text_content = "<Your Code Here>" * 400

# Function that sends the request
def get_completion(user_input):
    messages = [
        {
            "role": "system",
            "content": [
                {
                    "type": "text",
                    "text": long_text_content,
# Place the cache_control mark here, which creates a cache from the beginning of the prompt to the end of this content (i.e., the simulated code repository content).
                    "cache_control": {"type": "ephemeral"},
                }
            ],
        },
        {
            "role": "user",
            "content": user_input,
        },
    ]
    completion = client.chat.completions.create(
# Select a model that supports Explicit Cache
        model="qwen3.8-max",
        messages=messages,
    )
    return completion

# First request
first_completion = get_completion("What is the content of this code")
created_cache_tokens = first_completion.usage.prompt_tokens_details.cache_creation_input_tokens
print(f"Cache creation tokens for the first request: {created_cache_tokens}")
hit_cached_tokens = first_completion.usage.prompt_tokens_details.cached_tokens
print(f"Cache hit tokens for the first request: {hit_cached_tokens}")
print(f"Tokens that neither hit nor created the cache in the first request: {first_completion.usage.prompt_tokens-created_cache_tokens-hit_cached_tokens}")
print("=" * 20)
# Second request. The code content is identical; only the question has been changed.
second_completion = get_completion("What aspects of this code can be optimized")
created_cache_tokens = second_completion.usage.prompt_tokens_details.cache_creation_input_tokens
print(f"Cache creation tokens for the second request: {created_cache_tokens}")
hit_cached_tokens = second_completion.usage.prompt_tokens_details.cached_tokens
print(f"Cache hit tokens for the second request: {hit_cached_tokens}")
print(f"Tokens that neither hit nor created the cache in the second request: {second_completion.usage.prompt_tokens-created_cache_tokens-hit_cached_tokens}")
```
This example caches the content of a code repository as a prefix, and then asks different questions about the repository.
```
First request cache creation tokens: 1605
First request cache hit tokens: 0
First request tokens with no cache hit or cache creation: 13
====================
Second request cache creation tokens: 0
Second request cache hit tokens: 1605
Second request tokens with no cache hit or cache creation: 15
```
> To ensure model performance, the system appends a small number of internal tokens, which are billed at the standard input price. For more information, see [FAQ](/help/en/model-studio/context-cache#b728b718d5dxf).
Cache the tool list during Function Calling
When caching system messages in Function Calling scenarios, the `tools` parameter is cached as part of the system message. You must ensure that the tool definitions are exactly the same in every request (including tool order, field order, and field structure), and add the `cache_control` mark to the last content in messages.
The following is the complete process: the first request creates the cache, and the second request hits the cache.
```
from openai import OpenAI
import os

client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)

# Simulated code repository content, ensuring it exceeds the minimum 1024 Token threshold of Explicit Cache
long_text_content = "<Your Code Here>" * 400

# Tool definitions: ensure they are completely identical in every request (tool order, field order, field structure)
tools = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
"description": "Query the current weather information for a specified city",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
"description": "City name, such as Beijing, Shanghai, New York, etc."
                    },
                    "unit": {
                        "type": "string",
"description": "Temperature unit, celsius (Celsius) or fahrenheit (Fahrenheit), defaults to celsius",
                        "enum": ["celsius", "fahrenheit"]
                    }
                },
                "required": ["city"],
                "additionalProperties": False
            },
            "strict": True
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
"description": "Query the current date and time for a specified time zone",
            "parameters": {
                "type": "object",
                "properties": {
                    "timezone": {
                        "type": "string",
"description": "IANA time zone name, such as Asia/Shanghai, America/New_York, etc., defaults to Asia/Shanghai"
                    }
                },
                "required": [],
                "additionalProperties": False
            },
            "strict": True
        }
    },
    {
        "type": "function",
        "function": {
            "name": "convert_currency",
"description": "Convert currency amounts based on real-time exchange rates",
            "parameters": {
                "type": "object",
                "properties": {
                    "from_currency": {
                        "type": "string",
"description": "ISO 4217 code of the source currency, such as CNY, USD, EUR, etc."
                    },
                    "to_currency": {
                        "type": "string",
"description": "ISO 4217 code of the target currency"
                    },
                    "amount": {
                        "type": "number",
"description": "Amount to convert"
                    }
                },
                "required": ["from_currency", "to_currency", "amount"],
                "additionalProperties": False
            },
            "strict": True
        }
    }
]

def get_completion(user_input, messages=None):
    if messages is None:
        messages = [
            {
                "role": "system",
                "content": [
                    {
                        "type": "text",
                        "text": long_text_content,
# Place the cache_control mark here, which creates a cache block from the beginning of the messages array to the current content location.
# cache_control can only be added to the content of messages, not to tools
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
            }
        ]

    messages.append({"role": "user", "content": user_input})

    completion = client.chat.completions.create(
# Select a model that supports Explicit Cache
        model="qwen3.7-plus",
        messages=messages,
        tools=tools,
# Disable deep thinking mode
        extra_body={"enable_thinking": False},
    )
    return completion

# First request: create the cache
print("=== First request (cache creation) ===")
first_completion = get_completion("What's the weather like in Beijing right now?")
usage = first_completion.usage
print(f"Prompt Tokens: {usage.prompt_tokens}")
print(f"Cache creation tokens: {usage.prompt_tokens_details.cache_creation_input_tokens}")
print(f"Cache hit tokens: {usage.prompt_tokens_details.cached_tokens}")
print(f"Tools selected by the model: {[t.function.name for t in first_completion.choices[0].message.tool_calls or []]}")
print()

# Second request: the same system message, only the question content is changed, and the cache is hit
print("=== Second request (cache hit) ===")
messages = [
    {
        "role": "system",
        "content": [
            {
                "type": "text",
                "text": long_text_content,
                "cache_control": {"type": "ephemeral"},
            }
        ],
    }
]
second_completion = get_completion("What's the weather like in Shanghai right now?", messages=messages)
usage = second_completion.usage
print(f"Prompt Tokens: {usage.prompt_tokens}")
print(f"Cache creation tokens: {usage.prompt_tokens_details.cache_creation_input_tokens}")
print(f"Cache hit tokens: {usage.prompt_tokens_details.cached_tokens}")
print(f"Tools selected by the model: {[t.function.name for t in second_completion.choices[0].message.tool_calls or []]}")
```
Run the code to get output similar to the following:
```
=== First request (cache creation) ===
 Prompt Tokens: 2174
 Cache creation tokens: 2156
 Cache hit tokens: 0
 Model selected tool: ['get_weather']

 === Second request (cache hit) ===
 Prompt Tokens: 2174
 Cache creation tokens: 0
 Cache hit Token: 2156
 Model selected tool: ['get_weather']
```
Continuous multi-turn conversation
In daily chat multi-turn conversation scenarios, you can add the cache mark to the last content in the messages array of each request. Starting from the second turn, each request hits and refreshes the cache block created in the previous turn, and also creates a new cache block.
```
from openai import OpenAI
import os

client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
# The following is the URL for the Singapore region. When you make the call, replace WorkspaceId with your actual workspace ID. The URL varies by region.
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)

system_prompt = "You are a witty person." * 400
messages = [{"role": "system", "content": system_prompt}]

def get_completion(messages):
    completion = client.chat.completions.create(
        model="qwen3.8-max",
        messages=messages,
    )
    return completion

while True:
    user_input = input("Please enter:")
    messages.append({"role": "user", "content": [{"type": "text", "text": user_input, "cache_control": {"type": "ephemeral"}}]})
    completion = get_completion(messages)
    print(f"[AI Response] {completion.choices[0].message.content}")
    messages.append(completion.choices[0].message)
    created_cache_tokens = completion.usage.prompt_tokens_details.cache_creation_input_tokens
    hit_cached_tokens = completion.usage.prompt_tokens_details.cached_tokens
    uncached_tokens = completion.usage.prompt_tokens - created_cache_tokens - hit_cached_tokens
print(f"[Cache Info] Cache creation tokens: {created_cache_tokens}")
print(f"[Cache Info] Cache hit tokens: {hit_cached_tokens}")
print(f"[Cache Info] Tokens that neither hit nor created the cache: {uncached_tokens}")
```
Run the code above and enter questions to communicate with the large model. Each question hits the cache block created in the previous turn.

## Implicit Cache
deepseek-v4.1-flash supports only implicit caching. Setting `cache_control` does not create an explicit cache. In Chat Completions, check `usage.prompt_tokens_details.cached_tokens` for the number of tokens served from the cache.

### Supported models

#### Singapore
> The following models are all within the international deployment scope.
- **Full-modal models** Qwen Omni: `qwen3.8-omni-flash`
- **Text generation models** Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20, qwen3.7-max-2026-06-08, qwen-max Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen-plus Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen-flash Qwen Coder: qwen3-coder-flash Qwen Character: qwen-plus-character, qwen-flash-character, qwen-plus-character-ja Qwen open-source: qwen4-35b-a3b, qwen3.8-2.4t-a95b, qwen3.8-27b DeepSeek: deepseek-v4.1-flash, deepseek-v4.1-flash-1017, deepseek-v4.1-flash-1214, deepseek-v4-pro, deepseek-v4-pro-0813, deepseek-v4-flash-0731 GLM (deployed on Alibaba Cloud Model Studio): glm-5.4, glm-5.3, glm-5.3-prime, glm-5.2, glm-5.2-fast-preview, glm-5.1 Kimi (deployed on Alibaba Cloud Model Studio): kimi-k3.1-pro, kimi-k3.1-pro-prime, kimi-k3, kimi-k2.7-code Kimi (deployed by Moonshot AI): kimi/kimi-k3 GLM (deployed by Zhipu): ZHIPU/GLM-5.3, ZHIPU/GLM-5.2 Macaron (deployed by MindLab): mindlab/macaron-v1-tall, mindlab/macaron-v1.1-venti, mindlab/macaron-v1.1-coding-venti, mindlab/macaron-v1.1-venti-pro, mindlab/macaron-v1.1-venti-max, mindlab/macaron-v1.1-venti-ultra

#### China (Beijing)
- **Full-modal models** Qwen Omni: `qwen3.8-omni-flash`
- **Text generation models** Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20, qwen3.7-max-2026-06-08, qwen-max Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen-plus Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen-flash Qwen Coder: qwen3-coder-flash Qwen Character: qwen-plus-character, qwen-flash-character Qwen open-source: qwen4-35b-a3b, qwen3.8-2.4t-a95b, qwen3.8-27b DeepSeek: deepseek-v4.1-flash, deepseek-v4.1-flash-1017, deepseek-v4.1-flash-1214, deepseek-v4-pro, deepseek-v4-pro-0813, deepseek-v4-flash-0731 Kimi: kimi-k3.1-pro, kimi-k3.1-pro-prime, kimi-k3, kimi-k2.7-code, kimi-k2.6, kimi-k2.5 GLM: glm-5.4, glm-5.3, glm-5.3-prime, glm-5.2, glm-5.2-fast-preview, glm-5.1, glm-5 MiniMax: MiniMax-M2.5

#### United States (Virginia)
Different service deployment scopes support different models.
- **Global service deployment scope:** Full-modal models Qwen Omni: `qwen3.8-omni-flash` Text generation models Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20, qwen3.7-max-2026-06-08 Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen-plus Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen-flash Qwen Coder: qwen3-coder-flash Qwen open-source: qwen4-35b-a3b Qwen Character: qwen-plus-character, qwen-flash-character DeepSeek: deepseek-v4.1-flash, deepseek-v4.1-flash-1017, deepseek-v4.1-flash-1214, deepseek-v4-pro, deepseek-v4-pro-0813, deepseek-v4-flash-0731 Kimi (deployed on Alibaba Cloud Model Studio): kimi-k3.1-pro, kimi-k3, kimi-k2.7-code, kimi-k2.5 GLM (deployed on Alibaba Cloud Model Studio): glm-5.4, glm-5.3, glm-5.2, glm-5.1
- **United States service deployment scope:** Text generation models Qwen Max: qwen4-max, qwen3.8-max, qwen3.7-max Qwen Plus: qwen3.7-plus Qwen Flash: qwen3.8-flash, qwen3.7-flash DeepSeek: deepseek-v4-pro, deepseek-v4-pro-0813, deepseek-v4-flash-0731 GLM (deployed on Alibaba Cloud Model Studio): glm-5.3, glm-5.2

#### Germany (Frankfurt)
Different service deployment scopes support different models.
- **Global service deployment scope:** Full-modal models Qwen Omni: `qwen3.8-omni-flash` Text generation models Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20, qwen3.7-max-2026-06-08 Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26, qwen-plus Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15, qwen-flash Qwen Coder: qwen3-coder-flash Qwen open-source: qwen4-35b-a3b Qwen Character: qwen-plus-character DeepSeek: deepseek-v4.1-flash, deepseek-v4-pro, deepseek-v4.1-flash-1017, deepseek-v4.1-flash-1214, deepseek-v4-pro-0813, deepseek-v4-flash-0731 Kimi (deployed on Alibaba Cloud Model Studio): kimi-k3.1-pro, kimi-k3, kimi-k2.7-code, kimi-k2.5 GLM (deployed on Alibaba Cloud Model Studio): glm-5.4, glm-5.3, glm-5.2, glm-5.1
- **European Union service deployment scope:** Text generation models Qwen Plus: qwen-plus Qwen Flash: qwen3.8-flash

#### Hong Kong (China)
Different service deployment scopes support different models.
- **Global service deployment scope:** Qwen Omni: `qwen3.8-omni-flash` Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20, qwen3.7-max-2026-06-08 Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26 Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15 Qwen open-source: qwen4-35b-a3b Qwen Character: qwen-plus-character DeepSeek (deployed on Alibaba Cloud Model Studio): deepseek-v4.1-flash-1017, deepseek-v4.1-flash-1214, deepseek-v4.1-flash, deepseek-v4-pro-0813, deepseek-v4-flash-0731 GLM (deployed on Alibaba Cloud Model Studio): glm-5.4, glm-5.3, glm-5.2 KIMI (deployed on Alibaba Cloud Model Studio): kimi-k3.1-pro, kimi-k3, kimi-k2.7-code
- **Hong Kong (China) service deployment scope:** Text generation models Qwen Plus: qwen-plus Qwen Flash: qwen3.8-flash

#### Japan (Tokyo)
Different service deployment scopes support different models.
- **Japan service deployment scope:** Text generation models Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26 DeepSeek (deployed on Alibaba Cloud Model Studio): deepseek-v4-pro
- **Global service deployment scope:** Full-modal models Qwen Omni: `qwen3.8-omni-flash` Text generation models Qwen Max: qwen4-max, qwen3.8-max, qwen3.8-max-0902, qwen3.7-max, qwen3.7-max-2026-05-20 Qwen Plus: qwen3.7-plus, qwen3.7-plus-2026-05-26 Qwen Flash: qwen3.8-flash, qwen3.7-flash, qwen3.7-flash-2026-07-15 Qwen open-source: qwen4-35b-a3b Qwen Character: qwen-plus-character DeepSeek (deployed on Alibaba Cloud Model Studio): deepseek-v4.1-flash, deepseek-v4.1-flash-1017, deepseek-v4.1-flash-1214, deepseek-v4-pro, deepseek-v4-pro-0813, deepseek-v4-flash-0731 GLM (deployed on Alibaba Cloud Model Studio): glm-5.4, glm-5.3, glm-5.2, glm-5.1 Kimi (deployed on Alibaba Cloud Model Studio): kimi-k3.1-pro, kimi-k3, kimi-k2.5, kimi-k2.7-code

### How it works
When you send a request to a model that supports implicit caching, this feature is automatically enabled. The system works as follows:
- **Lookup**: After receiving a request, the system checks, based on the **prefix matching** principle, whether the cache contains a common prefix of the content in the `messages` array of the request.
- **Determination**: If the cache is hit, the system directly uses the cached result to perform inference on the subsequent parts. If the cache is not hit, the system processes the request as usual and stores the prefix of the current prompt in the cache for use by subsequent requests.
> The system periodically clears cache data that has not been used for a long time. The context cache hit probability is not 100%. Even if the request contexts are identical, the cache may still not be hit. The actual hit probability is determined by the system.
**Note**For models deployed on Alibaba Cloud Bailian that support implicit caching, when there is a common prefix of at least 1024 tokens between requests, that common prefix meets the technical conditions for implicit cache writes and hits. For GLM models deployed by Zhipu, the threshold is 512.
Reaching the minimum number of tokens does not guarantee a cache hit. Whether the cache is actually hit also depends on factors such as cache generation status, cache validity period, and system scheduling. Refer to the number of cache-hit tokens in the API response as the source of truth.

### Improve the cache hit probability
The hit logic of implicit caching determines whether the **prefixes** of different requests share duplicated content. To increase the hit probability, **place the duplicated content at the beginning of the prompt and the differing content at the end.**
- **Text models**: Suppose the system has cached "ABCD"; the request "ABE" may hit the "AB" part, while the request "BCD" cannot hit.
- **Visual understanding models:** Asking multiple questions about the **same image or video**: placing the image or video before the text information increases the hit probability. Asking the same question about **different images or videos**: placing the text information before the image or video increases the hit probability.

### Billing
Enabling implicit cache mode incurs no additional fees.
When a request hits the cache, the cache-hit input tokens are billed as `cached_token`, with discount ratios varying by model; input tokens that are not hit are billed at the standard `input_token` price. Output tokens are still billed at the original price.
- Models other than deepseek-v4.1-flash, deepseek-v4.1-flash-1017, deepseek-v4.1-flash-1214, deepseek-v4-pro, deepseek-v4-pro-0813, deepseek-v4-flash-0731, kimi-k3.1-pro-prime, qwen4-max, qwen4-35b-a3b, qwen3.8-max, qwen3.8-max-0902, qwen3.8-flash, qwen3.8-2.4t-a95b, qwen3.8-omni-flash, mindlab/macaron-v1-tall, mindlab/macaron-v1.1-venti, mindlab/macaron-v1.1-coding-venti, mindlab/macaron-v1.1-venti-pro, mindlab/macaron-v1.1-venti-max, mindlab/macaron-v1.1-venti-ultra: the unit price of `cached_token` is **20%** of the unit price of `input_token`
- qwen3.8-omni-flash: cache-hit input tokens are billed at a fixed unit price; for the unit price in each region, see [Model Price](/help/en/model-studio/model-pricing#ea2cc071fdn3e).
- deepseek-v4-pro: the unit price of `cached_token` is not 20% of the unit price of `input_token`; for the specific prices, see the Bailian console
- deepseek-v4.1-flash, deepseek-v4.1-flash-1017, deepseek-v4.1-flash-1214: `cached_token` is billed at a fixed unit price, which is $0.003 (off-peak) and $0.006 (peak) per million tokens in all regions.
- deepseek-v4-pro-0813, deepseek-v4-flash-0731: the unit price of `cached_token` is **10%** of the unit price of `input_token`
- kimi-k3.1-pro-prime: the unit price of `cached_token` is **5%** of the unit price of `input_token`
- qwen4-max, qwen4-35b-a3b, qwen3.8-max, qwen3.8-max-0902, qwen3.8-flash, qwen3.8-2.4t-a95b: the unit price of `cached_token` is not 20% of the unit price of `input_token`; for the specific prices, see the Bailian console
- GLM (deployed on Alibaba Cloud Model Studio): the `cached_token` unit price ratio varies by region; for the specific prices, see the Model Studio console. For glm-5.3, glm-5.3-prime, glm-5.2, and glm-5.2-fast-preview, the ratio is **20%** for the International deployment scope in Singapore and the US deployment scope in US (Virginia). It is **25%** in all other cases, including the Global deployment scope. For glm-5.1, the ratio is **18.57%** in Singapore and **20%** in other regions; glm-5 is **20%**; glm-5.4 is **20%** in Singapore and **25%** in other regions
- Macaron (deployed by MindLab): the unit price of `cached_token` is not 20% of the unit price of `input_token`; for the specific prices, see the model information pages ([mindlab/macaron-v1-tall](/help/en/model-studio/macaron-v1-tall-by-mindlab), [mindlab/macaron-v1.1-venti](/help/en/model-studio/macaron-v1-1-venti-by-mindlab), [mindlab/macaron-v1.1-coding-venti](/help/en/model-studio/macaron-v1-1-coding-venti-by-mindlab), [mindlab/macaron-v1.1-venti-pro](/help/en/model-studio/macaron-v1-1-venti-pro-by-mindlab), [mindlab/macaron-v1.1-venti-max](/help/en/model-studio/macaron-v1-1-venti-max-by-mindlab), [mindlab/macaron-v1.1-venti-ultra](/help/en/model-studio/macaron-v1-1-venti-ultra-by-mindlab)) or the Bailian console
Example: A request contains 10,000 input tokens, of which 5,000 hit the cache. The fee is calculated as follows:
- Cache-miss tokens (5,000): billed at 100% of the unit price
- Cache-hit tokens (5,000): billed at 20% of the unit price
The total input fee is 60% of that in the no-cache mode: (50% × 100%) + (50% × 20%) = 60%.
You can obtain the number of cache-hit tokens from the `cached_tokens` property in the [Response](/help/en/model-studio/context-cache#366ab5759d8ab).
> Calls via [OpenAI-compatible-Batch (file input)](/help/en/model-studio/batch-interfaces-compatible-with-openai) cannot enjoy the cache discount.

### Cache hit examples

#### Text generation models

#### OpenAI-compatible
After you call a model in an OpenAI-compatible manner and the implicit cache is triggered, you can get a response like the following. You can view the number of cache-hit tokens in `usage.prompt_tokens_details.cached_tokens` (this value is part of `usage.prompt_tokens`).
```
{
    "choices": [
        {
            "message": {
                "role": "assistant",
                "content": "I am a super-large-scale language model developed by Alibaba Cloud, and my name is Qwen."
            },
            "finish_reason": "stop",
            "index": 0,
            "logprobs": null
        }
    ],
    "object": "chat.completion",
    "usage": {
        "prompt_tokens": 3019,
        "completion_tokens": 104,
        "total_tokens": 3123,
        "prompt_tokens_details": {
            "cached_tokens": 2048
        }
    },
    "created": 1735120033,
    "system_fingerprint": null,
    "model": "qwen-plus",
    "id": "chatcmpl-6ada9ed2-7f33-9de2-8bb0-78bd4035025a"
}
```

#### DashScope
After you call a model by using the DashScope Python SDK or HTTP and the implicit cache is triggered, you can get a response like the following. You can view the number of cache-hit tokens in `usage.prompt_tokens_details.cached_tokens` (this value is part of `usage.input_tokens`.)
```
{
    "status_code": 200,
    "request_id": "f3acaa33-e248-97bb-96d5-cbeed34699e1",
    "code": "",
    "message": "",
    "output": {
        "text": null,
        "finish_reason": null,
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": "I am a large-scale language model from Alibaba Cloud, and my name is Qwen. I can generate various types of text, such as articles, stories, and poems, and can transform and expand them according to different scenarios and needs. In addition, I can answer various questions and provide help and solutions. If you have any questions or need help, please feel free to let me know at any time, and I will do my best to provide support. Please note that repeatedly sending the same content may not yield more detailed replies. You are advised to provide more specific information or vary your questions so that I can better understand your needs."
                }
            }
        ]
    },
    "usage": {
        "input_tokens": 3019,
        "output_tokens": 101,
        "prompt_tokens_details": {
            "cached_tokens": 2048
        },
        "total_tokens": 3120
    }
}
```

#### Anthropic-compatible
After you call a model in an Anthropic-compatible manner and the implicit cache is triggered, you can view the number of cache-hit tokens in `usage.cache_read_input_tokens` (this value is not counted in `usage.input_tokens` but reported separately).
```
{
    "id": "msg_01XFDUDYJgAACzvnptvVoYEL",
    "type": "message",
    "role": "assistant",
    "content": [
        {
            "type": "text",
            "text": "This content is duplicate placeholder text"
        }
    ],
    "model": "qwen3.7-max",
    "stop_reason": "end_turn",
    "usage": {
        "input_tokens": 82,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 1536,
        "output_tokens": 14
    }
}
```

#### Visual understanding models
These examples use qwen3.8-flash. Each request places the same image before the question and asks the model to name the animal in one English word. The HTTP responses from all three APIs show that the implicit cache served 2,304 input tokens.

#### OpenAI-compatible
`usage.prompt_tokens_details.cached_tokens` counts the cached tokens. These tokens are included in `usage.prompt_tokens`.
```
{
  "id": "chatcmpl-...",
  "object": "chat.completion",
  "created": 1798169888,
  "model": "qwen3.8-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "dog"
      },
      "finish_reason": "stop",
      "logprobs": null
    }
  ],
  "usage": {
    "prompt_tokens": 2539,
    "total_tokens": 2541,
    "completion_tokens": 2,
    "prompt_tokens_details": {
      "cached_tokens": 2304,
      "image_tokens": 2503,
      "text_tokens": 36
    },
    "completion_tokens_details": {
      "text_tokens": 2
    }
  }
}
```

#### DashScope
In this example, `usage.prompt_tokens_details.cached_tokens` counts the cached tokens. These tokens are included in `usage.input_tokens`.
```
{
  "request_id": "...",
  "output": {
    "choices": [
      {
        "finish_reason": "stop",
        "message": {
          "role": "assistant",
          "content": [
            {
              "text": "Dog"
            }
          ]
        },
        "index": 0
      }
    ]
  },
  "usage": {
    "input_tokens": 2539,
    "output_tokens": 2,
    "total_tokens": 2541,
    "input_tokens_details": {
      "text_tokens": 36,
      "image_tokens": 2503
    },
    "output_tokens_details": {
      "text_tokens": 2
    },
    "image_tokens": 2503,
    "prompt_tokens_details": {
      "cached_tokens": 2304
    }
  }
}
```

#### Anthropic-compatible
`usage.cache_read_input_tokens` counts cached tokens separately. In this example, `usage.input_tokens` includes only the 235 uncached input tokens.
```
{
  "id": "msg_...",
  "type": "message",
  "role": "assistant",
  "model": "qwen3.8-flash",
  "content": [
    {
      "type": "text",
      "text": "Dog"
    }
  ],
  "stop_reason": "end_turn",
  "stop_sequence": null,
  "usage": {
    "input_tokens": 235,
    "output_tokens": 2,
    "cache_creation_input_tokens": 0,
    "cache_read_input_tokens": 2304,
    "prompt_tokens_details": {
      "cached_tokens": 2304
    }
  }
}
```

### Typical scenarios
If your different requests share the same prefix information, context cache can effectively improve the inference speed of these requests, and reduce inference costs and time-to-first-token latency. The following are several typical application scenarios:
- **Question answering based on long text** Applicable to business scenarios where multiple requests are sent against a fixed long text (such as novels, textbooks, and legal documents). **Message array of the first request**
```
messages = [{"role": "system","content": "You are a Chinese language teacher who can help students with reading comprehension."},
          {"role": "user","content": "<article content> What thoughts and feelings does this text express?"}]
```
```
messages = [{"role": "system","content": "You are a Chinese language teacher who can help students with reading comprehension."},
          {"role": "user","content": "<article content> Please analyze the third paragraph of this text."}]
```
Although the questions differ, they are all based on the same article. The identical system prompt and article content constitute a large amount of repeated prefix information, with a high probability of cache hits. 2. **Code completion**
In code completion scenarios, the large language model performs code completion based on the code present in the context. As the user continues coding, the prefix part of the code remains unchanged. Context cache can cache the previous code to speed up completion. 3. **Multi-turn conversation**
To implement multi-turn conversations, the conversation information of each round must be added to the messages array, so each round's request shares the same prefix as the previous rounds, resulting in a high probability of cache hits.
```
messages=[{"role": "system","content": "You are a helpful assistant."},
          {"role": "user","content": "Who are you?"}]
```
```
messages=[{"role": "system","content": "You are a helpful assistant."},
          {"role": "user","content": "Who are you?"},
          {"role": "assistant","content": "I am Qwen, developed by Alibaba Cloud."},
          {"role": "user","content": "What can you do?"}]
```
As the number of conversation rounds increases, the inference speed and cost advantages brought by the cache become more pronounced. 4. **Role-playing or Few Shot**
In role-playing or few-shot learning scenarios, you usually need to include a large amount of information in the prompt to guide the output format of the large language model, so different requests share a large amount of repeated prefix information.
Taking a large language model playing a marketing expert as an example, the system prompt contains a large amount of text information. The following is an example of messages from two requests:
```
system_prompt = """You are an experienced marketing expert. Please provide detailed marketing advice for different products in the following format:

1. Target audience: xxx

2. Key selling points: xxx

3. Marketing channels: xxx
...
12. Long-term development strategy: xxx

Please make sure your suggestions are specific, actionable, and closely related to the product features."""

# The user message of the first request asks about a smartwatch
messages_1=[
  {"role": "system", "content": system_prompt},
  {"role": "user", "content": "Please provide marketing suggestions for a newly launched smartwatch."}
]

# The user message of the second request asks about a laptop; since the system_prompt is the same, there is a high probability of a Cache hit
messages_2=[
  {"role": "system", "content": system_prompt},
  {"role": "user", "content": "Please provide marketing suggestions for a newly launched laptop."}
]
```
With context cache, even if the user frequently changes the product type being asked about (for example, from smartwatches to laptops), the system can respond quickly after the cache is triggered. 5. **Video Understanding**
In video understanding scenarios, if you ask multiple questions about the same video, placing `video` before `text` increases the probability of cache hits; if you ask the same question about different videos, placing `text` before `video` increases the probability of cache hits. The following is an example of messages from two requests about the same video:
```
# The user message of the first request asks about the content of this video
messages1 = [
    {"role":"system","content":[{"text": "You are a helpful assistant."}]},
    {"role": "user",
        "content": [
            {"video": "https://help-static-aliyun-doc.aliyuncs.com/file-manage-files/zh-CN/20250328/eepdcq/phase_change_480p.mov"},
            {"text": "What is the content of this video?"}
        ]
    }
]

# The user message of the second request asks questions about video timestamps; since both questions are based on the same video, placing video before text gives a high probability of a Cache hit
messages2 = [
    {"role":"system","content":[{"text": "You are a helpful assistant."}]},
    {"role": "user",
        "content": [
            {"video": "https://help-static-aliyun-doc.aliyuncs.com/file-manage-files/zh-CN/20250328/eepdcq/phase_change_480p.mov"},
            {"text": "Please describe the series of activity events in the video, and output the start time (start_time), end time (end_time), and event (event) in JSON format. Do not output the ```json``` code block"}
        ]
    }
]
```

## FAQ

### Q: What is the validity period of context cache (how long can it be retained)?
A: The validity period of context cache depends on the cache type:
- **Explicit Cache**: The default validity period is 5 minutes, and it is reset to 5 minutes after each hit; if not hit within 5 minutes, the system automatically clears the cache block. For kimi-k3.1-pro and kimi-k3, the validity period can be set to 1 hour. For more information, see [Set cache validity period (TTL)](/help/en/model-studio/context-cache#explicit-cache-ttl).
- **Implicit cache**: Automatically managed by the system with no fixed validity period; the system periodically clears cache data that has not been used for a long time.
**Note**The validity period here refers to the lifecycle of context cache during API calls, which is not the same feature as the conversation history displayed in the **Debugging** panel of the **Experience Center**.

### Q: How do I disable implicit cache?
A: It cannot be disabled. Implicit cache is enabled for all applicable model requests on the premise that it does not affect response quality, and it reduces usage costs and improves response speed when the cache is hit.

### Q: Why is there no cache hit after I create an explicit cache?
A: Possible reasons are as follows:
- The cache is not hit within 5 minutes after creation, and the system clears the cache block after the validity period expires;
- When the interval between the last `content` and the existing cache block is greater than 20 `content` blocks, the cache is not hit. We recommend that you create a new cache block.

### Q: Is the validity period reset after an explicit cache hit?
A: Yes. Each hit resets the validity period of the cache block to 5 minutes.

### Q: Is Explicit Cache shared across different accounts?
A: No. Whether implicit cache or explicit cache, data is isolated at the account level and is not shared.

### Q: Is Explicit Cache shared across different models used by the same account?
A: No. Cache data is isolated across models and is not shared.

### Q: Why does input_tokens in usage not equal the sum of cache_creation_input_tokens and cached_tokens ?
A: To ensure model output quality, the backend service appends a small number of tokens (usually within 10) after the prompt provided by the user. These tokens come after the `cache_control` mark, so they are not counted toward cache creation or reads, but they are included in the total `input_tokens`.

### Q: How do I view the number of cache hit tokens over a period of time (by day/week)?
A: You can obtain cache hit data for a specified period in the following ways:
- **Monitoring:** On the "[Monitoring](https://modelstudio.console.alibabacloud.com/cn-beijing/model/telemetry)" page in the Model Studio console, select the target model and time range, and view the `cache_tokens` metric (statistics available at minute/hour granularity).
- **Billing details:** Export billing details from the "Bill Details" page in the Model Studio console, filter records related to "cache hit" (`cache`) by billing type, and group and aggregate them by date to obtain daily cache hit token metering data. For detailed operations, see [Bill query and cost management](/help/en/model-studio/bill-query-and-cost-management).