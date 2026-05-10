import logging
import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai.types import Tool, GoogleSearch, GenerateContentConfig

logger = logging.getLogger(__name__)

class Gemini():
    def __init__(self, api_key):  
        load_dotenv()
        self.client = {
            "key": api_key.strip()[:8] + "...." + api_key.strip()[-8:],
            "client": genai.Client(
                api_key=api_key.strip()
            )
        }
        self.models = os.getenv("GEMINI_MODELS").split(",")         
                        
    def get_response(self, query, _retries=1): 
        logger.info("Using Gemini account with key: %s", self.client.get("key"))
        
        if self.models:      
            try:
                model = self.models[0]
                logger.info("Using Open Gemini model: %s", model)
                response = self.client.get("client").models.generate_content(
                    model= model,
                    contents=str(query),
                    config=GenerateContentConfig(
                        tools=[Tool(google_search=GoogleSearch())] # This enables the search capability
                    )
                )
                content = response.text
                                
                return content, model
            
            except Exception as e:     
                #logger.error(e)               
                if "UNAVAILABLE" in str(e):                    
                    if _retries <= 3:
                        time.sleep(_retries*4)
                        logger.info("Retring... x%d", _retries)  
                        return self.get_response(query, _retries + 1)
                elif "RESOURCE_EXHAUSTED" in str(e): 
                    self.models.remove(model)             
                    if self.models:                
                        return self.get_response(query)
                    else:
                        logger.warning("No more Gemini models to try in this account...")  
        else:
            logger.warning("No more Gemini models to try in this account.") 
                
        return None, None
    
