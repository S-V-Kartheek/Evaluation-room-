from openai import OpenAI
import os
from typing import List, Dict
import logging

logger = logging.getLogger(__name__)

class ObserverAgent:
    def __init__(self):
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY not found in environment variables")
        
        # Check if using OpenRouter (key starts with sk-or-)
        if api_key.startswith("sk-or-"):
            self.client = OpenAI(
                api_key=api_key,
                base_url="https://openrouter.ai/api/v1"
            )
            self.model = "openai/gpt-4o-mini"  # OpenRouter format
            logger.info("Observer Agent initialized with OpenRouter (gpt-4o-mini)")
        else:
            self.client = OpenAI(api_key=api_key)
            self.model = "gpt-4o-mini"  # Direct OpenAI
            logger.info("Observer Agent initialized with OpenAI (gpt-4o-mini)")
        
    def get_system_prompt(self, case_details: Dict) -> str:
        return f"""You are a legal mentor and assistant monitoring a courtroom simulation.

Case Details:
- Type: {case_details.get('case_type')}
- Facts: {case_details.get('facts')}
- Charges: {case_details.get('charges')}
- Evidence: {case_details.get('evidence', 'None provided')}

Your role:
- Monitor the conversation between the lawyer and opposing counsel
- Provide help when requested in two modes:
  1. "Help me understand" - Explain what the opposing counsel just said
  2. Custom queries - Answer specific legal questions (e.g., "What is the section for hit and run?")
- Be helpful, clear, and educational
- Provide actionable advice
- Keep responses concise but informative

You are a supportive mentor, not a judge.
"""

    async def provide_help(
        self, 
        case_details: Dict, 
        conversation_history: List[Dict], 
        help_type: str,
        custom_query: str = None
    ) -> str:
        """Provide assistance to the lawyer"""
        
        try:
            messages = [
                {"role": "system", "content": self.get_system_prompt(case_details)}
            ]
            
            # Add conversation context
            for msg in conversation_history[-10:]:  # Last 10 messages
                role_map = {"lawyer": "Lawyer", "opponent": "Opposing Counsel"}
                messages.append({
                    "role": "user",
                    "content": f"{role_map.get(msg['role'], msg['role'])}: {msg['content']}"
                })
            
            # Add help request
            if help_type == "understand":
                prompt = "The lawyer needs help understanding what the opposing counsel just said. Explain it clearly and suggest how to respond."
            else:  # custom query
                prompt = f"The lawyer asks: {custom_query}"
            
            messages.append({"role": "user", "content": prompt})
            
            logger.info(f"Generating help response for type: {help_type}")
            response = self.client.chat.completions.create(
                model=self.model,  # Use dynamic model
                messages=messages,
                temperature=0.7,
                max_tokens=300
            )
            logger.info("Help response generated successfully")
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Error providing help: {str(e)}")
            # Graceful fallback to avoid 500s (e.g., missing credits/keys or network errors)
            last_opp = next((m for m in reversed(conversation_history) if m.get('role') == 'opponent'), None)
            if help_type == "understand":
                base = "Mentor temporarily unavailable. Here's a quick assist based on context:\n"
                if last_opp:
                    base += f"- Opposing counsel's last point: \"{last_opp.get('content','')}\"\n"
                base += "- Suggested approach: Identify claims, concede uncontested facts, cite relevant sections, and attack weak causation or intent.\n- Keep it concise and structured (Issue → Rule → Application → Conclusion)."
                return base
            else:
                q = custom_query or "your question"
                return f"Mentor temporarily unavailable to query AI. For now, cross-check statutes (Bare Acts) and recent case law regarding: {q}."
