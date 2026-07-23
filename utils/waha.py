
import logging
import os
from dotenv import load_dotenv
from urllib.parse import quote
import requests

# Configure logging for debugging and monitoring
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv() 

class WAHA():
    def __init__(self):
        self.base_url = os.getenv("WAHA_HOST")
        self.timeout = int(os.getenv("WAHA_TIMEOUT", "30"))
        self.headers = {
            'Content-Type': 'application/json',
            'X-Api-Key': f'{os.getenv("WAHA_API_KEY")}'
        }   
     
    def send_text(self, phone, message):
        url = f'{self.base_url}/api/sendText'

        # Prepare the data to be sent
        data={ 
            "chatId": phone,
            "text": message,
            "linkPreview": True,
            "linkPreviewHighQuality": True,
            "session": "default"
        }
        try:
            # Make the POST request with a timeout to avoid hanging indefinitely
            response = requests.post(url, headers=self.headers, json=data, timeout=self.timeout)            
            #logger.info(response.text)

            response.raise_for_status()
            response_json = response.json()
            return response_json

        except requests.exceptions.Timeout as e:
            logger.error("Request timed out: %s", e)
            return None
        except requests.exceptions.RequestException as e:
            logger.error("Request failed: %s", e)
            return None
        except Exception as e:
            logger.error(e)
            return None  
     
    def pin_message(self, chat_id, message_id):
        session = "default"
        url = f"{self.base_url}/api/{session}/chats/{quote(chat_id, safe='')}/messages/{quote(message_id, safe='')}/pin"

        # Prepare the data to be sent
        data={ 
            "duration": 2592000 #1 month
        }
        try:
            # Make the POST request with a timeout to avoid hanging indefinitely
            response = requests.post(url, headers=self.headers, json=data, timeout=self.timeout)
            #logger.info(response.text)

            response.raise_for_status()
            response_json = response.json()
            return response_json

        except requests.exceptions.Timeout as e:
            logger.error("Request timed out: %s", e)
            return None
        except requests.exceptions.RequestException as e:
            logger.error("Request failed: %s", e)
            return None
        except Exception as e:
            logger.error(e)
            return None  
     
    def get_group(self, group_id):
        session = 'default'
        url = f'{self.base_url}/api/{session}/groups/{quote(group_id, safe='')}'

        try:
            # Make the POST request with a timeout to avoid hanging indefinitely
            response = requests.get(url, headers=self.headers, timeout=self.timeout)
            #logger.info(response.text)

            response.raise_for_status()
            response_json = response.json()
            return response_json

        except requests.exceptions.Timeout as e:
            logger.error("Request timed out: %s", e)
            return None
        except requests.exceptions.RequestException as e:
            logger.error("Request failed: %s", e)
            return None
        except Exception as e:
            logger.error(e)
            return None  
    
    
    def join_group(self, code):
        session = 'default'
        url = f'{self.base_url}/api/{session}/groups/join'

        # Prepare the data to be sent
        data={
            "code": code
        }
        try:
            # Make the POST request with a timeout to avoid hanging indefinitely
            response = requests.post(url, headers=self.headers, json=data, timeout=self.timeout)
            logger.info(response.text)

            response.raise_for_status()
            response_json = response.json()
            return response_json

        except requests.exceptions.Timeout as e:
            logger.error("Request timed out: %s", e)
            return None
        except requests.exceptions.RequestException as e:
            logger.error("Request failed: %s", e)
            return None
        except Exception as e:
            logger.error(e)
            return None  
     