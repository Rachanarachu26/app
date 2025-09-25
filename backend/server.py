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
    try:
        if not file.filename:
            raise HTTPException(status_code=400, detail="No file provided")
            
        # Validate file type
        allowed_types = ['application/pdf', 'image/jpeg', 'image/png', 'image/jpg']
        if file.content_type not in allowed_types:
            raise HTTPException(status_code=400, detail="Unsupported file type")
        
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
    """Get explanation for a specific form field"""
    try:
        chat = get_llm_chat()
        
        prompt = f"""
        Explain the form field "{field_name}" for a {form_type} form in {language}.
        Provide:
        1. A clear description of what this field is for
        2. A realistic example of how to fill it
        3. Any helpful tips
        
        Respond in JSON format:
        {{
            "field_name": "{field_name}",
            "description": "clear explanation",
            "example": "realistic example",
            "language": "{language}",
            "tips": ["tip1", "tip2"]
        }}
        """
        
        user_message = UserMessage(text=prompt)
        response = await chat.send_message(user_message)
        
        try:
            # Parse AI response as JSON
            explanation_data = json.loads(response)
            return FieldExplanation(**explanation_data)
        except json.JSONDecodeError:
            # Fallback if AI doesn't return proper JSON
            return FieldExplanation(
                field_name=field_name,
                description=f"This field is used to enter your {field_name.replace('_', ' ')}.",
                example="Example value",
                language=language,
                tips=[f"Make sure to enter valid {field_name.replace('_', ' ')}"]
            )
            
    except Exception as e:
        logging.error(f"Error explaining field: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to generate explanation")

@api_router.post("/chat", response_model=ChatResponse)
async def chat_with_assistant(chat_message: ChatMessage):
    """Chat with the form filling assistant"""
    try:
        chat = get_llm_chat()
        
        context_prompt = f"User is asking about forms"
        if chat_message.form_context:
            context_prompt += f" (Form context: {chat_message.form_context})"
        
        prompt = f"""
        {context_prompt}
        
        User question in {chat_message.language}: {chat_message.message}
        
        Please respond in {chat_message.language} with:
        1. A helpful answer to their question
        2. Relevant suggestions if applicable
        
        Be conversational, friendly, and supportive. Focus on helping them complete their form successfully.
        """
        
        user_message = UserMessage(text=prompt)
        response = await chat.send_message(user_message)
        
        return ChatResponse(
            response=response,
            suggestions=["Try asking about specific field requirements", "Request form templates", "Ask for autofill suggestions"]
        )
        
    except Exception as e:
        logging.error(f"Error in chat: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to process chat message")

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