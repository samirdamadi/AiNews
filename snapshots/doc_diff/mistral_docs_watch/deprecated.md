# Deprecated features

Source: /resources/deprecated

> Find the deprecated Mistral features, what replaces them, and the legacy guides kept for reference.

These pages document features that are deprecated and no longer actively supported. They stay available as a reference while you migrate existing code.

### Deprecated features and their replacements

When a feature has a replacement, migrate to it.

| Deprecated feature                                                                                                                  | Replacement                                                                                                 |
| ----------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| [Fine-tuning API (legacy)](/resources/deprecated/customization)                                                                     | No replacement documented                                                                                   |
| [Native reasoning (deprecated)](/resources/deprecated/native-reasoning) with `magistral-small-latest` and `magistral-medium-latest` | [Reasoning](/inference/conversations/reasoning) with `mistral-small-latest` or `mistral-medium-3-5`         |
| [Fine-tuning](/resources/deprecated/finetuning), including text and vision fine-tuning and Classifier Factory                       | No replacement documented                                                                                   |
| [Moderation & Guardrailing (deprecated)](/resources/deprecated/guardrailing): `mistral-moderation-2411` and `safe_prompt`           | [Moderation & Guardrailing](/studio/safety-moderation) with `mistral-moderation-2603` and Custom Guardrails |

### In this section

- [Fine-tuning API (legacy)](/resources/deprecated/customization): Customize a model for your application with the legacy guide.
- [Native reasoning (deprecated)](/resources/deprecated/native-reasoning): Use the Magistral reasoning models, their system prompt, and their thinking output.
- [Fine-tuning](/resources/deprecated/finetuning): Fine-tune text and vision models, and build classifiers with Classifier Factory.
- [Moderation & Guardrailing (deprecated)](/resources/deprecated/guardrailing): Review mistral-moderation-2411 and the safe_prompt flag.

## Sub-pages

Full content of this page and its sub-pages: /llms-full.txt

- [Fine-tuning API (legacy)](/resources/deprecated/customization.md): Follow a step-by-step method to customize a model for your application, from defining behavior and evals to tuning and monitoring.
- [Fine-tuning](/resources/deprecated/finetuning.md): Compare fine-tuning with prompting, review common fine-tuning use cases, and find the deprecated fine-tuning services.
  - [Classifier Factory](/resources/deprecated/finetuning/classifier-factory.md): Prepare a dataset, create fine-tuning jobs, and use or delete custom classifier models for moderation, intent detection and more.
  - [Text & Vision Fine-tuning](/resources/deprecated/finetuning/text-vision-finetuning.md): Prepare datasets, create and manage fine-tuning jobs for text and vision models in Studio or the API, and use the resulting models.
- [Moderation & Guardrailing (deprecated)](/resources/deprecated/guardrailing.md): Review the deprecated moderation model and safe_prompt flag, and migrate to the current moderation service and Custom Guardrails.
  - [Mistral Moderation 2411](/resources/deprecated/guardrailing/mistral-moderation-2411.md): Review the policy categories of the deprecated mistral-moderation-2411 model and migrate to mistral-moderation-2603 and moderation_llm_v2.
  - [Safe Prompt](/resources/deprecated/guardrailing/safe-prompt.md): Enable the deprecated safe_prompt flag to prepend a guardrail system prompt, and see its results and self-reflection moderation.
- [Native reasoning (deprecated)](/resources/deprecated/native-reasoning.md): Use the deprecated Magistral native reasoning models with chat completions, read their thinking chunks, and migrate from version 2506.