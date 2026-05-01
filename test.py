import os
from openai import OpenAI

token = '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'
endpoint = "https://models.github.ai/inference"
model = "openai/gpt-4.1"

client = OpenAI(
    base_url=endpoint,
    api_key=token,
)

response = client.chat.completions.create(
    messages=[
        {
            "role": "system",
            "content": "You are a helpful assistant.",
        },
        {
            "role": "user",
            "content": "What is the capital of France?",
        }
    ],
    model=model
)

print(response.choices[0].message.content)

