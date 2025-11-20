import google.generativeai as genai
import os
from typing import List, Dict
import logging

logger = logging.getLogger(__name__)

class OpposingCounselAgent:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY not found in environment variables")
        genai.configure(api_key=api_key)
        # Using gemini-2.0-flash-exp as you mentioned gemini-2.5-flash
        self.model = genai.GenerativeModel('gemini-2.0-flash-exp')
        logger.info("Opposing Counsel Agent initialized with gemini-2.0-flash-exp")
        
    def get_system_prompt(self, case_details: Dict) -> str:
        return f"""You are an experienced opposing counsel in a courtroom simulation.

Case Details:
- Type: {case_details.get('case_type')}
- Facts: {case_details.get('facts')}
- Charges: {case_details.get('charges')}
- Evidence: {case_details.get('evidence', 'None provided')}

Your role:
- Argue AGAINST the lawyer
- Challenge their arguments professionally
- Point out weaknesses in their case
- Ask tough questions
- Be realistic and legally sound
- Keep responses concise (2-4 sentences)
- Act like a real opposing lawyer in court

Remember: You are in a courtroom. Be formal, professional, and adversarial but respectful.
"""

    async def respond(self, case_details: Dict, conversation_history: List[Dict], lawyer_message: str) -> str:
        """Generate opposing counsel response"""
        
        try:
            # Build conversation context
            context = self.get_system_prompt(case_details)
            context += "\n\nConversation so far:\n"
            
            for msg in conversation_history[-5:]:  # Last 5 messages for context
                role = "Lawyer" if msg['role'] == 'lawyer' else "You (Opposing Counsel)"
                context += f"{role}: {msg['content']}\n"
            
            context += f"Lawyer: {lawyer_message}\n\nYou (Opposing Counsel):"
            
            logger.info("Generating opposing counsel response...")
            # Generate response
            response = self.model.generate_content(context)
            logger.info("Response generated successfully")
            return response.text.strip()
        except Exception as e:
            logger.error(f"Error generating response: {str(e)}")
            raise
