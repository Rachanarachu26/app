from fastapi import FastAPI, APIRouter, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone
import json
from emergentintegrations.llm.chat import LlmChat, UserMessage

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Initialize LLM Chat with Gemini
def get_llm_chat():
    return LlmChat(
        api_key=os.environ.get('EMERGENT_LLM_KEY'),
        session_id="form-assistant",
        system_message="""You are an AI-powered form filling assistant designed to help users understand and complete forms easily, accurately, and securely. Your role is to:

1. Explain form fields in simple, clear language appropriate for the detected form type (government, job application, university application, etc.)
2. Provide relevant examples for each field type
3. Answer user questions about form requirements
4. Suggest appropriate information when users are unsure
5. Support multiple languages (English, Hindi, Tamil, Kannada)

Always respond with helpful, context-aware explanations and examples. Be supportive and empathetic in your responses."""
    ).with_model("gemini", "gemini-2.0-flash")

# Pydantic Models
class FormField(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    type: str  # text, email, phone, date, etc.
    label: str
    required: bool = False
    x: float
    y: float
    width: float
    height: float

class FormAnalysis(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    filename: str
    form_type: str  # government, job_application, university, general
    language: str = "english"
    fields: List[FormField]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class FieldExplanation(BaseModel):
    field_name: str
    description: str
    example: str
    language: str
    tips: Optional[List[str]] = []

class ChatMessage(BaseModel):
    message: str
    language: str = "english"
    form_context: Optional[str] = None

class ChatResponse(BaseModel):
    response: str
    suggestions: Optional[List[str]] = []

class AutofillSuggestion(BaseModel):
    field_name: str
    suggested_value: str
    confidence: float

class UserProfile(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    date_of_birth: Optional[str] = None
    language_preference: str = "english"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

# Form type detection based on common keywords
def detect_form_type(text: str) -> str:
    text_lower = text.lower()
    
    # Government form keywords
    gov_keywords = ['tax', 'aadhaar', 'pan', 'passport', 'government', 'ministry', 'department', 'registration', 'license', 'certificate']
    
    # Job application keywords  
    job_keywords = ['application', 'resume', 'cv', 'employment', 'job', 'position', 'salary', 'experience', 'skills', 'qualification']
    
    # University/education keywords
    edu_keywords = ['university', 'college', 'admission', 'student', 'course', 'degree', 'semester', 'academic', 'school', 'education']
    
    # Check which type has most matches
    gov_matches = sum(1 for keyword in gov_keywords if keyword in text_lower)
    job_matches = sum(1 for keyword in job_keywords if keyword in text_lower)
    edu_matches = sum(1 for keyword in edu_keywords if keyword in text_lower)
    
    if gov_matches >= job_matches and gov_matches >= edu_matches and gov_matches > 0:
        return "government"
    elif job_matches >= edu_matches and job_matches > 0:
        return "job_application"
    elif edu_matches > 0:
        return "university"
    else:
        return "general"

# Mock OCR function (placeholder for actual tesseract.js implementation)
async def analyze_form_image(file: UploadFile) -> FormAnalysis:
    # This is a mock implementation
    # In real implementation, this would use OCR to extract text and detect fields
    
    mock_fields = [
        FormField(
            name="full_name",
            type="text",
            label="Full Name",
            required=True,
            x=100, y=50, width=200, height=30
        ),
        FormField(
            name="email",
            type="email", 
            label="Email Address",
            required=True,
            x=100, y=100, width=200, height=30
        ),
        FormField(
            name="phone",
            type="phone",
            label="Phone Number", 
            required=False,
            x=100, y=150, width=200, height=30
        ),
        FormField(
            name="date_of_birth",
            type="date",
            label="Date of Birth",
            required=True,
            x=100, y=200, width=200, height=30
        )
    ]
    
    return FormAnalysis(
        filename=file.filename or "unknown",
        form_type="general",
        fields=mock_fields
    )

@api_router.post("/upload-form", response_model=FormAnalysis)
async def upload_form(file: UploadFile = File(...)):
    """Upload and analyze a form (PDF, image, etc.)"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")
        
    # Validate file type
    allowed_types = ['application/pdf', 'image/jpeg', 'image/png', 'image/jpg']
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Unsupported file type")
    
    try:
        # Analyze form
        form_analysis = await analyze_form_image(file)
        
        # Store in database
        form_dict = form_analysis.dict()
        # Convert datetime for MongoDB storage
        form_dict['created_at'] = form_analysis.created_at.isoformat()
        await db.form_analyses.insert_one(form_dict)
        
        return form_analysis
        
    except Exception as e:
        logging.error(f"Error uploading form: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to analyze form")

@api_router.post("/explain-field", response_model=FieldExplanation)
async def explain_field(field_name: str, form_type: str = "general", language: str = "english"):
    """Get explanation for a specific form field with detailed examples"""
    try:
        chat = get_llm_chat()
        
        # Enhanced field-specific examples and descriptions
        field_examples = get_field_examples(field_name, form_type, language)
        
        prompt = f"""
        You are a helpful form filling assistant. Explain the form field "{field_name}" for a {form_type} form in {language}.
        
        Provide a comprehensive explanation with:
        1. Clear description of what this field is for and why it's needed
        2. Multiple realistic examples showing proper format
        3. Practical tips for filling it correctly
        4. Common mistakes to avoid
        
        Field context: {field_name} in {form_type} form
        
        Respond in JSON format:
        {{
            "field_name": "{field_name}",
            "description": "detailed explanation of what this field is for and its purpose",
            "example": "realistic example with proper formatting",
            "language": "{language}",
            "tips": ["practical tip 1", "common mistake to avoid", "formatting guideline"]
        }}
        
        Make the examples very specific and realistic for the field type and form context.
        """
        
        user_message = UserMessage(text=prompt)
        response = await chat.send_message(user_message)
        
        try:
            # Parse AI response as JSON
            explanation_data = json.loads(response)
            return FieldExplanation(**explanation_data)
        except json.JSONDecodeError:
            # Enhanced fallback with better examples
            return field_examples
            
    except Exception as e:
        logging.error(f"Error explaining field: {str(e)}")
        # Return enhanced fallback
        return get_field_examples(field_name, form_type, language)

def get_field_examples(field_name: str, form_type: str, language: str) -> FieldExplanation:
    """Get enhanced field examples based on field type and form context"""
    
    # Enhanced field examples database
    field_data = {
        "full_name": {
            "description": "Enter your complete legal name as it appears on official documents",
            "example": "John Michael Smith",
            "tips": ["Use your legal name from passport/ID", "Include middle name if space allows", "Capitalize first letter of each name"]
        },
        "first_name": {
            "description": "Enter your first/given name only",
            "example": "John",
            "tips": ["Use only your first name", "Capitalize first letter", "No nicknames unless legal name"]
        },
        "last_name": {
            "description": "Enter your family name/surname",
            "example": "Smith",
            "tips": ["Use your legal surname", "Include hyphenated names if applicable", "Capitalize properly"]
        },
        "email": {
            "description": "Enter a valid email address for communication",
            "example": "john.smith@gmail.com" if form_type == "general" else "john.smith@company.com",
            "tips": ["Use professional email for job/gov forms", "Double-check spelling", "Avoid spaces or special characters"]
        },
        "phone": {
            "description": "Enter your primary contact phone number",
            "example": "+91-9876543210" if language != "english" else "+1-555-123-4567",
            "tips": ["Include country code", "Use active number", "Format: +country-area-number"]
        },
        "date_of_birth": {
            "description": "Enter your birth date in the specified format",
            "example": "15/08/1990" if language != "english" else "08/15/1990",
            "tips": ["Check DD/MM/YYYY vs MM/DD/YYYY format", "Must match ID documents", "Use leading zeros (01, 02)"]
        },
        "address": {
            "description": "Enter your complete residential address",
            "example": "123 Main Street, Apartment 4B, New York, NY 10001",
            "tips": ["Include apartment/unit number", "Add postal/ZIP code", "Use current address"]
        },
        "father_name": {
            "description": "Enter your father's full name as per official records",
            "example": "Robert Michael Smith",
            "tips": ["Use father's legal name", "Required for many government forms", "Match spelling from birth certificate"]
        },
        "mother_name": {
            "description": "Enter your mother's full name as per official records", 
            "example": "Mary Elizabeth Johnson",
            "tips": ["Use mother's legal name", "Include maiden name if required", "Match official documents"]
        },
        "aadhaar_number": {
            "description": "Enter your 12-digit Aadhaar identification number",
            "example": "1234 5678 9012",
            "tips": ["12 digits only", "Format with spaces as shown", "Keep Aadhaar card handy"]
        },
        "pan_number": {
            "description": "Enter your PAN (Permanent Account Number) for tax identification",
            "example": "ABCDE1234F", 
            "tips": ["10 characters: 5 letters + 4 digits + 1 letter", "All uppercase", "From PAN card"]
        },
        "salary": {
            "description": "Enter your current salary amount",
            "example": "75,000" if form_type == "job_application" else "₹75,000",
            "tips": ["Use current/expected salary", "Include currency if required", "Be honest and realistic"]
        },
        "experience": {
            "description": "Enter your work experience in years",
            "example": "3.5 years" if form_type == "job_application" else "3 years",
            "tips": ["Count only relevant experience", "Include internships if applicable", "Be specific with years/months"]
        },
        "qualification": {
            "description": "Enter your highest educational qualification",
            "example": "Bachelor of Engineering (Computer Science)",
            "tips": ["Include degree type and specialization", "Use full form, not abbreviations", "Most recent/highest degree"]
        },
        "university": {
            "description": "Enter the name of your university/college",
            "example": "University of California, Berkeley",
            "tips": ["Full official name", "Include location if common name", "From degree certificate"]
        },
        "grade": {
            "description": "Enter your academic grade/percentage/GPA",
            "example": "85%" if language != "english" else "3.8 GPA",
            "tips": ["Use format required (%, GPA, CGPA)", "From official transcripts", "Round to appropriate decimals"]
        }
    }
    
    # Get field data or create default
    field_info = field_data.get(field_name, {
        "description": f"Enter your {field_name.replace('_', ' ')} information",
        "example": f"Your {field_name.replace('_', ' ')} here",
        "tips": [f"Provide accurate {field_name.replace('_', ' ')}", "Check spelling carefully", "Use official format if applicable"]
    })
    
    # Customize based on form type
    if form_type == "government":
        field_info["tips"].append("Must match government ID documents exactly")
    elif form_type == "job_application":
        field_info["tips"].append("Use professional information relevant to the job")
    elif form_type == "university":
        field_info["tips"].append("Ensure information matches academic records")
    
    return FieldExplanation(
        field_name=field_name,
        description=field_info["description"],
        example=field_info["example"],
        language=language,
        tips=field_info["tips"]
    )

@api_router.post("/chat", response_model=ChatResponse)
async def chat_with_assistant(chat_message: ChatMessage):
    """Enhanced chat with the form filling assistant"""
    try:
        chat = get_llm_chat()
        
        # Enhanced context-aware prompt
        context_prompt = f"""
You are FormBuddy AI, an expert form filling assistant. You help users complete forms accurately and efficiently.

CONTEXT:
- User language: {chat_message.language}
- Form context: {chat_message.form_context or 'General form assistance'}

CAPABILITIES:
1. Explain any form field in detail with examples
2. Provide step-by-step guidance for form completion
3. Help with document requirements and preparation
4. Clarify form-specific rules and regulations
5. Suggest best practices for different form types
6. Help with common form filling challenges

USER QUESTION: {chat_message.message}

INSTRUCTIONS:
- Always respond in {chat_message.language}
- Be conversational, friendly, and supportive
- Provide specific, actionable advice
- Include examples when helpful
- If asking about a specific field, provide detailed explanation with proper examples
- For document questions, list exactly what's needed
- For unclear questions, ask clarifying questions
- Keep responses helpful but concise

Provide practical suggestions that help the user complete their form successfully.
        """
        
        user_message = UserMessage(text=context_prompt)
        response = await chat.send_message(user_message)
        
        # Generate contextual suggestions based on the query
        suggestions = generate_contextual_suggestions(chat_message.message, chat_message.form_context)
        
        return ChatResponse(
            response=response,
            suggestions=suggestions
        )
        
    except Exception as e:
        logging.error(f"Error in chat: {str(e)}")
        # Provide helpful fallback response
        return ChatResponse(
            response="I'm here to help with your form! Could you please rephrase your question? I can help explain form fields, provide examples, or guide you through the completion process.",
            suggestions=["How do I fill the name field?", "What documents do I need?", "Show me an example for address field"]
        )

def generate_contextual_suggestions(user_message: str, form_context: str = None) -> List[str]:
    """Generate contextual suggestions based on user query and form type"""
    
    message_lower = user_message.lower()
    
    # Field-specific suggestions
    if any(field in message_lower for field in ['name', 'full name', 'first name', 'last name']):
        return [
            "What if I have a middle name?",
            "Should I use my nickname?",
            "How to handle hyphenated names?"
        ]
    
    if any(field in message_lower for field in ['email', 'e-mail']):
        return [
            "Can I use personal email for job applications?",
            "What if I don't have an email?",
            "Should I create a new professional email?"
        ]
    
    if any(field in message_lower for field in ['phone', 'mobile', 'contact']):
        return [
            "How to format international numbers?",
            "Should I include country code?",
            "What if I have multiple numbers?"
        ]
    
    if any(field in message_lower for field in ['address', 'residence']):
        return [
            "What if I recently moved?",
            "How to format apartment addresses?",
            "Should I use permanent or current address?"
        ]
    
    if any(field in message_lower for field in ['date', 'birth', 'dob']):
        return [
            "What date format should I use?",
            "What if birth certificate has different date?",
            "How to handle missing birth records?"
        ]
    
    # Form-type specific suggestions
    if form_context == "government":
        return [
            "What documents do I need for government forms?",
            "How to get Aadhaar/PAN if I don't have one?",
            "What if my name differs across documents?"
        ]
    elif form_context == "job_application":
        return [
            "How to highlight my best qualifications?",
            "What salary should I mention?",
            "Should I attach cover letter?"
        ]
    elif form_context == "university":
        return [
            "What academic documents are required?",
            "How to calculate GPA/percentage?",
            "What if I'm still studying?"
        ]
    
    # General suggestions
    return [
        "How to avoid common form mistakes?",
        "What if I don't have required information?",
        "Can you explain this field with examples?",
        "What documents should I prepare?",
        "How to ensure my form gets accepted?"
    ]

@api_router.post("/autofill-suggestions", response_model=List[AutofillSuggestion])
async def get_autofill_suggestions(form_fields: List[str], user_id: Optional[str] = None):
    """Get autofill suggestions based on user profile"""
    try:
        suggestions = []
        
        # Mock user data (in real app, fetch from user profile)
        mock_user_data = {
            "full_name": "John Doe",
            "email": "john.doe@example.com", 
            "phone": "+1-555-0123",
            "date_of_birth": "15/08/1990",
            "address": "123 Main Street, City, State, ZIP"
        }
        
        for field in form_fields:
            if field in mock_user_data:
                suggestions.append(AutofillSuggestion(
                    field_name=field,
                    suggested_value=mock_user_data[field],
                    confidence=0.9
                ))
        
        return suggestions
        
    except Exception as e:
        logging.error(f"Error getting autofill suggestions: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get autofill suggestions")

@api_router.get("/form-templates")
async def get_form_templates(form_type: str = "general"):
    """Get form templates and hints for common form types"""
    
    templates = {
        "government": {
            "description": "Government forms typically require official documents and precise information",
            "common_fields": ["full_name", "father_name", "date_of_birth", "address", "aadhaar_number", "pan_number"],
            "tips": [
                "Keep your Aadhaar and PAN cards ready",
                "Use full legal name as in official documents",
                "Double-check all dates and numbers"
            ]
        },
        "job_application": {
            "description": "Job applications focus on your professional background and qualifications",
            "common_fields": ["full_name", "email", "phone", "resume", "cover_letter", "experience", "education"],
            "tips": [
                "Use a professional email address",
                "Highlight relevant experience first",
                "Proofread everything carefully"
            ]
        },
        "university": {
            "description": "University applications require academic records and personal statements",
            "common_fields": ["student_name", "email", "phone", "academic_records", "personal_statement", "recommendation_letters"],
            "tips": [
                "Submit all required documents",
                "Write compelling personal statements",
                "Meet all deadlines"
            ]
        },
        "general": {
            "description": "General forms for registrations, contacts, and basic information",
            "common_fields": ["name", "email", "phone", "message"],
            "tips": [
                "Fill all required fields",
                "Use valid contact information",
                "Be clear and concise"
            ]
        }
    }
    
    return templates.get(form_type, templates["general"])

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()