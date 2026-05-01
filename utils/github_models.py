import logging
import os
from dotenv import load_dotenv
from openai import OpenAI

logger = logging.getLogger(__name__)

class GithubModels():
    def __init__(self):     
        load_dotenv()  
        endpoint = "https://models.github.ai/inference"
        api_keys = os.getenv("GITHUB_TOKENS").split(",")
        
        self.clients = [
            {
                "key": api_key.strip()[:8] + "..." + api_key.strip()[-4:],
                "client": OpenAI(
                    api_key = api_key.strip(),
                    base_url = endpoint
                ) 
            } for api_key in api_keys
        ]
        
        self.models = os.getenv("GITHUB_MODELS").split(",")
            
        
    def get_response(self, query):  
        if self.clients:
            client = self.clients[0]
            logger.info("Using Github account with key: %s", client.get("key"))
            
            if self.models:      
                try:    
                    model = self.models.pop()
                    logger.info("Using OpenAI model: %s", model)
                    response = client.get("client").chat.completions.create(
                        model = model,
                        messages=[
                            {"role": "user", "content": query}                
                        ],
                    )
                    content = response.choices[0].message.content
                    
                    return content, model
                except Exception as e:                          
                    if self.models:                
                        return self.get_response(query)                    
                    else:
                        logger.warning("No more OpenAI models to try.... Moving to next client")
                        self.clients.remove(client)
                        self.models = os.getenv("GITHUB_MODELS").split(",")
                        if self.clients:
                            return self.get_response(query)
                        else:
                            logger.warning("No more GitHub accounts to try.")
            else:
                logger.warning("No more OpenAI models to try.")
        else:
            logger.warning("No more GitHub accounts to try.")
                
        return None, None
