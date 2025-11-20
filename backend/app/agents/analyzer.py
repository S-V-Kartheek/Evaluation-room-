from openai import OpenAI
import os
from typing import List, Dict, Tuple
import logging

logger = logging.getLogger(__name__)

class AnalyzerAgent:
    def __init__(self):
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY not found in environment variables")
        
        # Check if using OpenRouter
        if api_key.startswith("sk-or-"):
            self.client = OpenAI(
                api_key=api_key,
                base_url="https://openrouter.ai/api/v1"
            )
            self.model = "openai/gpt-4o-mini"
            logger.info("Analyzer Agent initialized with OpenRouter (gpt-4o-mini)")
        else:
            self.client = OpenAI(api_key=api_key)
            self.model = "gpt-4o-mini"
            logger.info("Analyzer Agent initialized with OpenAI (gpt-4o-mini)")
        
    async def analyze_case(
        self, 
        case_details: Dict, 
        conversation_history: List[Dict]
    ) -> Tuple[float, List[str]]:
        """Analyze the case and return win probability and cons"""
        
        try:
            logger.info("Starting case analysis...")
            # Build analysis prompt
            conversation_text = "\n".join([
                f"{msg['role'].title()}: {msg['content']}" 
                for msg in conversation_history
            ])
            
            prompt = f"""You are an expert legal analyst. Analyze this courtroom simulation.

Case Details:
- Type: {case_details.get('case_type')}
- Facts: {case_details.get('facts')}
- Charges: {case_details.get('charges')}
- Evidence: {case_details.get('evidence', 'None provided')}

Conversation:
{conversation_text}

Provide:
1. Win probability (0-100%) based on the lawyer's performance and case strength. IMPORTANT: Analyze the case fairly and provide a realistic probability. DO NOT default to 60%.
2. List of case weaknesses/cons (3-5 points)

Format your response EXACTLY as:
WIN_PROBABILITY: [number]
CONS:
- [weakness 1]
- [weakness 2]
- [weakness 3]
...
"""

            response = self.client.chat.completions.create(
                model=self.model,  # Use dynamic model
                messages=[
                    {"role": "system", "content": "You are an expert legal analyst providing objective case assessments. Evaluate each case individually and provide varied win probabilities based on the specific case details and lawyer's performance."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,  # Increased temperature for more variability
                max_tokens=500
            )
            
            # Parse response
            result = response.choices[0].message.content.strip()
            logger.info("Analysis complete, parsing results...")
            
            # Extract win probability
            win_prob = 50.0  # default
            if "WIN_PROBABILITY:" in result:
                try:
                    prob_str = result.split("WIN_PROBABILITY:")[1].split("\n")[0].strip()
                    win_prob = float(prob_str.replace("%", "").strip())
                except Exception as e:
                    logger.error(f"Error parsing win probability: {str(e)}")
                    # Don't use hardcoded value, keep the default
            
            # Extract cons
            cons = []
            if "CONS:" in result:
                cons_section = result.split("CONS:")[1].strip()
                cons = [
                    line.strip().lstrip("-").strip() 
                    for line in cons_section.split("\n") 
                    if line.strip() and line.strip().startswith("-")
                ]
            
            logger.info(f"Analysis result: {win_prob}% win probability, {len(cons)} weaknesses")
            return win_prob, cons
        except Exception as e:
            logger.error(f"Error analyzing case: {str(e)}")
            # Fallback heuristic to keep app usable without external API
            cons: List[str] = []
            facts = (case_details or {}).get('facts', '')
            charges = (case_details or {}).get('charges', '')
            if not conversation_history:
                cons.append("No argumentation provided yet; the case has not been developed.")
            if len(facts) < 50:
                cons.append("Case facts are too brief; add specifics, timelines, and corroboration.")
            if not charges:
                cons.append("Charges are unspecified or unclear; clarify statutory sections.")
            if not cons:
                cons = ["Opposition raised challenges that need direct rebuttal with statutes and precedent."]
            return 50.0, cons
