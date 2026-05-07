import logging
import os
from dotenv import load_dotenv
from google import genai

logger = logging.getLogger(__name__)

class Gemini():
    def __init__(self):        
        load_dotenv()
        api_keys = os.getenv("GEMINI_API_KEYS").split(",")
        self.clients = [
            {
                "key": api_key.strip()[:8] + "...." + api_key.strip()[-8:],
                "client": genai.Client(
                    api_key=api_key.strip()
                )
            } for api_key in api_keys
        ]
        self.models = os.getenv("GEMINI_MODELS").split(",")         
                        
    def get_response(self, query):  
        if self.clients:
            client = self.clients[0]
            logger.info("Using Gemini account with key: %s", client.get("key"))
            
            if self.models:      
                try:
                    model = self.models[0]
                    logger.info("Using Open Gemini model: %s", model)
                    response = client.get("client").models.generate_content(
                        model= model,
                        contents=str(query)
                    )
                    content = response.text
                    
                    return content, model
                except Exception as e: 
                    logger.error(e)                   
                    if "overloaded" in str(e):
                        return self.get_response(query)
                    elif "RESOURCE_EXHAUSTED" in str(e): 
                        self.models.remove(model)             
                        if self.models:                
                            return self.get_response(query)
                        else:
                            logger.warning("No more Gemini models to try in this account.... Moving to the next account")    
                            self.clients.remove(client)                        
                            self.models = os.getenv("GEMINI_MODELS").split(",")  
                            if self.clients:     
                                return self.get_response(query)
                            else:
                                logger.warning("No more Gemini acounts to try.")
            else:
                logger.warning("No more Gemini models to try in this account.")        
        else:
            logger.warning("No more Gemini acounts to try.")
                
        return None, None
    
