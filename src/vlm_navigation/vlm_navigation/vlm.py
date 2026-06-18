import asyncio
from io import BytesIO
from PIL import Image as PILImage
from ollama import AsyncClient # type: ignore

class VisionLanguageModel:
    def __init__(self, client=AsyncClient(host='http://localhost:11434'), model_name="qwen3.5:latest"):
        self.client = client
        self.model_name = model_name

    async def prompt_vlm(self, prompt, image=None):
        """
        Sends a prompt and an optional image to the VLM.
        
        Exceptions (TimeoutError, Ollama errors) are explicitly dropped 
        to be caught and handled by the calling workflow.
        """
        message_content = {
            "role": "user",
            "content": prompt
        }

        if image is not None:
            img = PILImage.fromarray(image)
            buf = BytesIO()
            img.save(buf, format="JPEG")
            message_content["images"] = [buf.getvalue()]

        full_response = ""
   
        async with asyncio.timeout(120.0): 
            stream = await self.client.chat(
                model=self.model_name,
                messages=[message_content],
                think=False,
                stream=True,
                keep_alive=-1,
                options={"temperature": 0}
            )

            async for chunk in stream:
                token = chunk['message']['content']
                print(token, end='', flush=True)
                full_response += token

            print('\n')
        
        return full_response
        