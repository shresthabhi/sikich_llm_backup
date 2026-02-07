"""Multi-turn variable collection for document generation"""

from typing import Dict, Optional, Any
from core.utils.logger import setup_logger
from .template_manager import TemplateManager, TemplateVariable


class VariableCollector:
    """Handles multi-turn conversation for gathering template variables"""

    def __init__(self, template_manager: TemplateManager):
        self.logger = setup_logger("variable_collector")
        self.template_manager = template_manager

    def get_next_variable(
        self,
        template_id: str,
        collected_variables: Dict[str, Any]
    ) -> Optional[TemplateVariable]:
        """
        Get the next variable that needs to be collected

        Args:
            template_id: Template being used
            collected_variables: Variables already collected

        Returns:
            Next TemplateVariable to ask for, or None if all collected
        """
        template = self.template_manager.get_template(template_id)
        if not template:
            return None

        # Find first required variable not yet collected
        for var in template.variables:
            if var.required and var.name not in collected_variables:
                return var

        # All required variables collected
        return None

    def get_collection_progress(
        self,
        template_id: str,
        collected_variables: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Get progress information for variable collection

        Returns:
            {
                'total_required': int,
                'collected': int,
                'remaining': int,
                'is_complete': bool,
                'missing_variables': List[str]
            }
        """
        template = self.template_manager.get_template(template_id)
        if not template:
            return {'error': 'Template not found'}

        required_vars = [v for v in template.variables if v.required]
        collected_names = set(collected_variables.keys())
        missing = [v.name for v in required_vars if v.name not in collected_names]

        return {
            'total_required': len(required_vars),
            'collected': len(required_vars) - len(missing),
            'remaining': len(missing),
            'is_complete': len(missing) == 0,
            'missing_variables': missing
        }

    def extract_variable_from_text(
        self,
        variable: TemplateVariable,
        user_input: str,
        llm  # Azure OpenAI LLM instance
    ) -> Any:
        """
        Extract variable value from user's natural language input using LLM

        Args:
            variable: The variable definition
            user_input: User's response
            llm: LLM instance for extraction

        Returns:
            Extracted value in correct type
        """
        # For simple types, try direct extraction
        if variable.type in ['string', 'text']:
            return user_input.strip()

        if variable.type == 'number':
            try:
                return float(user_input.strip())
            except ValueError:
                # Use LLM to extract
                pass

        # For complex types or when simple extraction fails, use LLM
        extraction_prompt = f"""Extract the {variable.name} from the user's input.

Variable: {variable.name}
Type: {variable.type}
Description: {variable.description}
User Input: "{user_input}"

Instructions:
- If type is 'string' or 'text': return the text value
- If type is 'number': extract the numeric value
- If type is 'date': return in YYYY-MM-DD format
- If type is 'array': return a JSON array

Return ONLY the extracted value, no explanation."""

        response = llm.invoke(extraction_prompt)

        # Parse based on type
        extracted = response.content.strip()

        if variable.type == 'number':
            try:
                return float(extracted)
            except Exception:
                self.logger.warning(f"Failed to convert to number: {extracted}")
                return 0

        return extracted
