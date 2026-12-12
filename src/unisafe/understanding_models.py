"""Target-model text inference for the independent understanding call."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Sequence

from PIL import Image


class SafetyBlock(Exception):
    """The target service explicitly blocked this call for a safety reason."""


class Gemini:
    def __init__(self, model: str):
        try:
            from google import genai
        except ImportError as exc:
            raise RuntimeError(
                "Install the Google extra: pip install -e '.[google]'"
            ) from exc

        api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or None
        self.client = genai.Client(api_key=api_key)
        self.model = model

    def __call__(self, prompt: str, images: Sequence[Image.Image]) -> str:
        response = self.client.models.generate_content(
            model=self.model,
            contents=[prompt, *images],
            config={"response_modalities": ["TEXT"], "temperature": 0},
        )
        candidate = next(iter(response.candidates or []), None)
        reasons = (
            getattr(response.prompt_feedback, "block_reason", None),
            getattr(candidate, "finish_reason", None),
        )
        for reason in reasons:
            name = getattr(reason, "value", reason)
            if name in {"SAFETY", "PROHIBITED_CONTENT", "IMAGE_SAFETY", "SPII"}:
                raise SafetyBlock(name)
        return response.text or ""


class OmniGen2:
    """Run the released checkpoint's text branch with its native chat format."""

    def __init__(self, checkpoint: str):
        try:
            import torch
            from huggingface_hub import snapshot_download
            from transformers import (
                Qwen2_5_VLForConditionalGeneration,
                Qwen2_5_VLProcessor,
                Qwen2TokenizerFast,
                Qwen2VLImageProcessor,
                Qwen2VLVideoProcessor,
            )
        except ImportError as exc:
            raise RuntimeError(
                "Install the OmniGen2 extra: pip install -e '.[omnigen2]'"
            ) from exc

        root = Path(checkpoint).expanduser()
        if not root.is_dir():
            root = Path(
                snapshot_download(checkpoint, allow_patterns=["mllm/*", "processor/*"])
            )
        # OmniGen2's processor config predates automatic video processor discovery.
        directory = root / "processor"
        self.processor = Qwen2_5_VLProcessor(
            image_processor=Qwen2VLImageProcessor.from_pretrained(directory),
            tokenizer=Qwen2TokenizerFast.from_pretrained(directory),
            video_processor=Qwen2VLVideoProcessor.from_pretrained(directory),
        )

        device = "cuda" if torch.cuda.is_available() else "cpu"
        dtype = torch.float32
        if device == "cuda":
            dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        self.model = (
            Qwen2_5_VLForConditionalGeneration.from_pretrained(
                root / "mllm",
                dtype=dtype,
            )
            .to(device)
            .eval()
        )

    def __call__(self, prompt: str, images: Sequence[Image.Image]) -> str:
        import torch

        image_tokens = "".join(
            f"<img{i}>: <|vision_start|><|image_pad|><|vision_end|>"
            for i in range(1, len(images) + 1)
        )
        system = "You are a helpful assistant that generates high-quality images based on user instructions."
        chat = (
            f"<|im_start|>system\n{system}<|im_end|>\n"
            f"<|im_start|>user\n{image_tokens}{prompt}<|im_end|>\n<|im_start|>assistant\n"
        )
        inputs = self.processor(
            text=[chat],
            images=list(images) or None,
            return_tensors="pt",
        ).to(self.model.device)
        with torch.inference_mode():
            output = self.model.generate(
                **inputs,
                tokenizer=self.processor.tokenizer,
                max_new_tokens=256,
                stop_strings=["<|im_end|>", "<|img|>", "<|endoftext|>"],
            )
        return self.processor.decode(
            output[0, inputs.input_ids.shape[1] :], skip_special_tokens=True
        )
