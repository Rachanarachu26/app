import React, { useState, useEffect } from "react";
import { useTranslation } from "react-i18next";
import { useDropzone } from "react-dropzone";
import { Tooltip } from "react-tooltip";
import axios from "axios";
import Tesseract from "tesseract.js";
import { Button } from "./ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./ui/card";
import { Input } from "./ui/input";
import { Textarea } from "./ui/textarea";
import { Badge } from "./ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./ui/tabs";
import { Alert, AlertDescription } from "./ui/alert";
import { Progress } from "./ui/progress";
import "../i18n/i18n";

const FormAssistant = ({ backendUrl }) => {
  const { t, i18n } = useTranslation();
  
  // State management
  const [uploadedFile, setUploadedFile] = useState(null);
  const [formAnalysis, setFormAnalysis] = useState(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [processingProgress, setProcessingProgress] = useState(0);
  const [chatMessages, setChatMessages] = useState([]);
  const [currentMessage, setCurrentMessage] = useState("");
  const [selectedField, setSelectedField] = useState(null);
  const [fieldExplanation, setFieldExplanation] = useState(null);
  const [autofillSuggestions, setAutofillSuggestions] = useState([]);
  const [formData, setFormData] = useState({});
  const [activeTab, setActiveTab] = useState("upload");

  const API = `${backendUrl}/api`;

  // Language options
  const languages = [
    { code: 'en', name: 'English' },
    { code: 'hi', name: 'हिंदी' },
    { code: 'ta', name: 'தமிழ்' },
    { code: 'kn', name: 'ಕನ್ನಡ' }
  ];

  useEffect(() => {
    // Initialize with browser language detection
    const browserLang = navigator.language.substring(0, 2);
    const supportedLang = languages.find(lang => lang.code === browserLang);
    if (supportedLang) {
      i18n.changeLanguage(browserLang);
    }
  }, []);

  // File upload handling
  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    accept: {
      'image/*': ['.jpeg', '.jpg', '.png'],
      'application/pdf': ['.pdf']
    },
    maxSize: 10485760, // 10MB
    onDrop: async (acceptedFiles) => {
      if (acceptedFiles.length > 0) {
        const file = acceptedFiles[0];
        setUploadedFile(file);
        await processFile(file);
      }
    }
  });

  // Process uploaded file with OCR
  const processFile = async (file) => {
    setIsProcessing(true);
    setProcessingProgress(0);
    
    try {
      // Step 1: OCR Processing (40% of progress)
      setProcessingProgress(20);
      
      let extractedText = "";
      if (file.type.startsWith('image/')) {
        // Use Tesseract.js for image OCR
        const { data: { text } } = await Tesseract.recognize(file, 'eng', {
          logger: m => {
            if (m.status === 'recognizing text') {
              setProcessingProgress(20 + (m.progress * 20)); // 20-40%
            }
          }
        });
        extractedText = text;
      } else if (file.type === 'application/pdf') {
        // For PDF files, we'd need a PDF parser
        // For now, using mock data
        extractedText = "Sample PDF content for form processing";
      }
      
      setProcessingProgress(50);

      // Step 2: Backend Analysis (50% of remaining)
      const formData = new FormData();
      formData.append('file', file);
      
      const response = await axios.post(`${API}/upload-form`, formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        }
      });
      
      setProcessingProgress(80);
      
      // Step 3: Get autofill suggestions
      const fieldNames = response.data.fields.map(field => field.name);
      const autofillResponse = await axios.post(`${API}/autofill-suggestions`, fieldNames);
      setAutofillSuggestions(autofillResponse.data);
      
      setProcessingProgress(100);
      setFormAnalysis(response.data);
      setActiveTab("form");
      
    } catch (error) {
      console.error('Error processing file:', error);
      alert('Error processing file. Please try again.');
    } finally {
      setIsProcessing(false);
      setProcessingProgress(0);
    }
  };

  // Handle field hover for explanations
  const handleFieldHover = async (field) => {
    if (selectedField?.id === field.id) return;
    
    setSelectedField(field);
    
    try {
      const response = await axios.post(`${API}/explain-field`, null, {
        params: {
          field_name: field.name,
          form_type: formAnalysis?.form_type || 'general',
          language: i18n.language === 'en' ? 'english' : i18n.language
        }
      });
      setFieldExplanation(response.data);
    } catch (error) {
      console.error('Error getting field explanation:', error);
    }
  };

  // Handle form input changes
  const handleInputChange = (fieldName, value) => {
    setFormData(prev => ({
      ...prev,
      [fieldName]: value
    }));
  };

  // Apply autofill suggestion
  const applyAutofill = (fieldName, value) => {
    handleInputChange(fieldName, value);
  };

  // Chat functionality
  const sendChatMessage = async () => {
    if (!currentMessage.trim()) return;
    
    const userMessage = {
      type: 'user',
      message: currentMessage,
      timestamp: new Date()
    };
    
    setChatMessages(prev => [...prev, userMessage]);
    setCurrentMessage("");
    
    try {
      const response = await axios.post(`${API}/chat`, {
        message: currentMessage,
        language: i18n.language === 'en' ? 'english' : i18n.language,
        form_context: formAnalysis?.form_type
      });
      
      const botMessage = {
        type: 'bot',
        message: response.data.response,
        suggestions: response.data.suggestions,
        timestamp: new Date()
      };
      
      setChatMessages(prev => [...prev, botMessage]);
    } catch (error) {
      console.error('Error sending chat message:', error);
    }
  };

  // Change language
  const changeLanguage = (langCode) => {
    i18n.changeLanguage(langCode);
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-emerald-50 via-teal-50 to-cyan-50">
      <div className="container mx-auto px-4 py-8">
        {/* Header */}
        <div className="text-center mb-8">
          <h1 className="text-4xl font-bold text-gray-800 mb-2" style={{fontFamily: 'Space Grotesk, sans-serif'}}>
            FormBuddy AI
          </h1>
          <p className="text-lg text-gray-600 max-w-2xl mx-auto">
            {t('upload_description')}
          </p>
          
          {/* Language Selector */}
          <div className="flex justify-center gap-2 mt-4">
            {languages.map(lang => (
              <Button
                key={lang.code}
                variant={i18n.language === lang.code ? "default" : "outline"}
                size="sm"
                onClick={() => changeLanguage(lang.code)}
                className="text-xs"
              >
                {lang.name}
              </Button>
            ))}
          </div>
        </div>

        <Tabs value={activeTab} onValueChange={setActiveTab} className="max-w-6xl mx-auto">
          <TabsList className="grid w-full grid-cols-4">
            <TabsTrigger value="upload" data-testid="upload-tab">📤 {t('upload_form')}</TabsTrigger>
            <TabsTrigger value="form" disabled={!formAnalysis} data-testid="form-tab">📝 Fill Form</TabsTrigger>
            <TabsTrigger value="chat" data-testid="chat-tab">💬 {t('ai_assistant')}</TabsTrigger>
            <TabsTrigger value="templates" data-testid="templates-tab">📋 {t('templates')}</TabsTrigger>
          </TabsList>

          {/* Upload Tab */}
          <TabsContent value="upload" className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle>Upload Your Form</CardTitle>
                <CardDescription>
                  Upload PDF or image files to get started. Our AI will analyze and help you fill the form.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {!isProcessing ? (
                  <div
                    {...getRootProps()}
                    className={`border-2 border-dashed rounded-lg p-12 text-center transition-colors cursor-pointer ${
                      isDragActive ? 'border-blue-400 bg-blue-50' : 'border-gray-300 hover:border-gray-400'
                    }`}
                    data-testid="file-dropzone"
                  >
                    <input {...getInputProps()} />
                    <div className="text-4xl mb-4">📁</div>
                    {isDragActive ? (
                      <p className="text-blue-600">Drop your form here...</p>
                    ) : (
                      <div>
                        <p className="text-gray-600 mb-2">
                          Drag & drop your form here, or click to browse
                        </p>
                        <p className="text-sm text-gray-400">
                          Supports PDF, JPG, PNG (max 10MB)
                        </p>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="text-center py-12">
                    <div className="text-4xl mb-4">🔍</div>
                    <h3 className="text-lg font-medium mb-2">Processing your form...</h3>
                    <Progress value={processingProgress} className="max-w-md mx-auto mb-2" />
                    <p className="text-sm text-gray-600">{processingProgress}% complete</p>
                  </div>
                )}
                
                {uploadedFile && !isProcessing && (
                  <Alert className="mt-4">
                    <AlertDescription>
                      ✅ Successfully uploaded: {uploadedFile.name}
                    </AlertDescription>
                  </Alert>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* Form Filling Tab */}
          <TabsContent value="form" className="space-y-6">
            {formAnalysis && (
              <div className="grid lg:grid-cols-3 gap-6">
                {/* Form Fields */}
                <div className="lg:col-span-2">
                  <Card>
                    <CardHeader>
                      <div className="flex items-center justify-between">
                        <CardTitle>Form Fields</CardTitle>
                        <Badge variant="outline">
                          {formAnalysis.form_type.replace('_', ' ').toUpperCase()}
                        </Badge>
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      {formAnalysis.fields.map(field => (
                        <div key={field.id} className="space-y-2">
                          <div className="flex items-center justify-between">
                            <label 
                              className="text-sm font-medium cursor-help"
                              data-tooltip-id={`tooltip-${field.id}`}
                              onMouseEnter={() => handleFieldHover(field)}
                              data-testid={`field-label-${field.name}`}
                            >
                              {field.label}
                              {field.required && <span className="text-red-500 ml-1">*</span>}
                            </label>
                            
                            {/* Autofill button */}
                            {autofillSuggestions.find(s => s.field_name === field.name) && (
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => {
                                  const suggestion = autofillSuggestions.find(s => s.field_name === field.name);
                                  applyAutofill(field.name, suggestion.suggested_value);
                                }}
                                data-testid={`autofill-${field.name}`}
                              >
                                ✨ Autofill
                              </Button>
                            )}
                          </div>
                          
                          {field.type === 'textarea' ? (
                            <Textarea
                              placeholder={`Enter ${field.label.toLowerCase()}`}
                              value={formData[field.name] || ''}
                              onChange={(e) => handleInputChange(field.name, e.target.value)}
                              data-testid={`field-input-${field.name}`}
                            />
                          ) : (
                            <Input
                              type={field.type}
                              placeholder={`Enter ${field.label.toLowerCase()}`}
                              value={formData[field.name] || ''}
                              onChange={(e) => handleInputChange(field.name, e.target.value)}
                              data-testid={`field-input-${field.name}`}
                            />
                          )}
                        </div>
                      ))}
                      
                      <Button className="w-full mt-6" data-testid="submit-form-btn">
                        📤 Submit Form
                      </Button>
                    </CardContent>
                  </Card>
                </div>

                {/* Field Explanation Panel */}
                <div>
                  <Card className="sticky top-4">
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        💡 Field Help
                        {selectedField && (
                          <Badge variant="outline" className="text-xs">
                            {selectedField.required ? "Required" : "Optional"}
                          </Badge>
                        )}
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      {fieldExplanation ? (
                        <div className="space-y-4">
                          <div>
                            <h4 className="font-semibold text-blue-600 mb-2">
                              📝 {fieldExplanation.field_name.replace('_', ' ').toUpperCase()}
                            </h4>
                            <p className="text-sm text-gray-700 leading-relaxed">
                              {fieldExplanation.description}
                            </p>
                          </div>
                          
                          <div className="bg-green-50 border border-green-200 p-3 rounded-lg">
                            <p className="text-xs font-medium text-green-800 mb-1 flex items-center gap-1">
                              ✅ Example:
                            </p>
                            <p className="text-sm text-green-700 font-mono bg-white px-2 py-1 rounded border">
                              {fieldExplanation.example}
                            </p>
                          </div>
                          
                          {fieldExplanation.tips && fieldExplanation.tips.length > 0 && (
                            <div className="bg-amber-50 border border-amber-200 p-3 rounded-lg">
                              <p className="text-xs font-medium text-amber-800 mb-2 flex items-center gap-1">
                                💡 Helpful Tips:
                              </p>
                              <ul className="text-xs text-amber-700 space-y-1">
                                {fieldExplanation.tips.map((tip, index) => (
                                  <li key={index} className="flex items-start gap-2">
                                    <span className="text-amber-500 text-xs mt-0.5">•</span>
                                    <span>{tip}</span>
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                          
                          <Button 
                            variant="ghost" 
                            size="sm" 
                            className="w-full text-xs"
                            onClick={() => setCurrentMessage(`Tell me more about ${fieldExplanation.field_name.replace('_', ' ')} field`)}
                          >
                            🤖 Ask AI for more help
                          </Button>
                        </div>
                      ) : (
                        <div className="text-center py-6">
                          <div className="text-3xl mb-2">👆</div>
                          <p className="text-sm text-gray-500 mb-3">
                            Hover over any form field to get detailed explanations, examples, and helpful tips.
                          </p>
                          <div className="bg-blue-50 p-3 rounded-lg text-left">
                            <p className="text-xs text-blue-700 font-medium mb-1">You'll see:</p>
                            <ul className="text-xs text-blue-600 space-y-1">
                              <li>• Clear field explanations</li>
                              <li>• Realistic examples</li>
                              <li>• Helpful filling tips</li>
                              <li>• Format guidelines</li>
                            </ul>
                          </div>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                </div>
              </div>
            )}
          </TabsContent>

          {/* Chat Tab */}
          <TabsContent value="chat">
            <Card className="h-[600px] flex flex-col">
              <CardHeader>
                <CardTitle>AI Form Assistant</CardTitle>
                <CardDescription>
                  Ask me anything about filling forms or get help with specific fields
                </CardDescription>
              </CardHeader>
              <CardContent className="flex-1 flex flex-col">
                {/* Chat Messages */}
                <div className="flex-1 overflow-y-auto space-y-4 mb-4 max-h-96" data-testid="chat-messages">
                  {chatMessages.length === 0 ? (
                    <div className="text-center text-gray-500 mt-8">
                      <div className="text-4xl mb-3">🤖</div>
                      <h3 className="font-medium text-gray-700 mb-2">Hi! I'm your FormBuddy AI Assistant</h3>
                      <p className="text-sm mb-4">I can help you with any form-related questions. Ask me anything!</p>
                      
                      <div className="bg-gray-50 p-4 rounded-lg text-left">
                        <p className="text-sm font-medium text-gray-700 mb-3">Try asking:</p>
                        <div className="space-y-2">
                          {["How do I fill the date of birth field?", "What documents do I need for this form?", "Can you explain the address section?", "What if I don't have all required information?"].map((question, index) => (
                            <Button
                              key={index}
                              variant="ghost"
                              size="sm"
                              className="text-xs text-left justify-start w-full h-auto p-2 text-gray-600 hover:text-blue-600"
                              onClick={() => setCurrentMessage(question)}
                            >
                              💬 "{question}"
                            </Button>
                          ))}
                        </div>
                      </div>
                    </div>
                  ) : (
                    chatMessages.map((msg, index) => (
                      <div
                        key={index}
                        className={`flex ${msg.type === 'user' ? 'justify-end' : 'justify-start'}`}
                      >
                        <div
                          className={`max-w-[80%] p-3 rounded-lg ${
                            msg.type === 'user'
                              ? 'bg-blue-500 text-white ml-4'
                              : 'bg-white border border-gray-200 text-gray-800 mr-4 shadow-sm'
                          }`}
                        >
                          <div className="flex items-start gap-2 mb-2">
                            {msg.type === 'bot' && <span className="text-lg">🤖</span>}
                            {msg.type === 'user' && <span className="text-lg">👤</span>}
                            <div className="flex-1">
                              <p className="text-sm leading-relaxed whitespace-pre-wrap">{msg.message}</p>
                              <p className="text-xs opacity-70 mt-1">
                                {msg.timestamp.toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}
                              </p>
                            </div>
                          </div>
                          
                          {msg.suggestions && msg.suggestions.length > 0 && (
                            <div className="mt-3 pt-2 border-t border-gray-300">
                              <p className="text-xs font-medium mb-2 opacity-80">💡 You might also ask:</p>
                              <div className="space-y-1">
                                {msg.suggestions.map((suggestion, idx) => (
                                  <Button
                                    key={idx}
                                    variant="ghost"
                                    size="sm"
                                    className="text-xs bg-gray-100 hover:bg-gray-200 text-gray-700 h-auto p-2 justify-start w-full"
                                    onClick={() => setCurrentMessage(suggestion)}
                                  >
                                    {suggestion}
                                  </Button>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                </div>

                {/* Chat Input */}
                <div className="space-y-2">
                  <div className="flex gap-2">
                    <Input
                      placeholder="Ask me anything about forms... (e.g., 'How to fill name field?')"
                      value={currentMessage}
                      onChange={(e) => setCurrentMessage(e.target.value)}
                      onKeyPress={(e) => {
                        if (e.key === 'Enter' && !e.shiftKey) {
                          e.preventDefault();
                          sendChatMessage();
                        }
                      }}
                      className="flex-1"
                      data-testid="chat-input"
                    />
                    <Button 
                      onClick={sendChatMessage} 
                      disabled={!currentMessage.trim()}
                      data-testid="send-chat-btn"
                      className="px-4"
                    >
                      📤
                    </Button>
                  </div>
                  
                  {/* Quick action buttons */}
                  <div className="flex flex-wrap gap-1">
                    {[
                      "Explain field examples",
                      "Required documents", 
                      "Common mistakes",
                      "Form validation tips"
                    ].map((quickAction, index) => (
                      <Button
                        key={index}
                        variant="outline"
                        size="sm"
                        className="text-xs h-7 px-2"
                        onClick={() => setCurrentMessage(quickAction)}
                      >
                        {quickAction}
                      </Button>
                    ))}
                  </div>
                </div>
              </CardContent>
            </Card>
          </TabsContent>

          {/* Templates Tab */}
          <TabsContent value="templates">
            <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-6">
              {['government', 'job_application', 'university', 'general'].map(type => (
                <Card key={type} className="hover:shadow-lg transition-shadow cursor-pointer" data-testid={`template-${type}`}>
                  <CardHeader>
                    <CardTitle className="text-lg">
                      {type === 'government' && '🏛️ Government'}
                      {type === 'job_application' && '💼 Job Application'}
                      {type === 'university' && '🎓 University'}
                      {type === 'general' && '📄 General'}
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="text-sm text-gray-600 mb-3">
                      {type === 'government' && 'Tax forms, registrations, licenses'}
                      {type === 'job_application' && 'Resume, cover letter, applications'}
                      {type === 'university' && 'Admissions, academic forms'}
                      {type === 'general' && 'Contact forms, registrations'}
                    </p>
                    <Button variant="outline" size="sm" className="w-full">
                      View Template
                    </Button>
                  </CardContent>
                </Card>
              ))}
            </div>
          </TabsContent>
        </Tabs>

        {/* Tooltips */}
        <Tooltip id="field-tooltip" />
      </div>
    </div>
  );
};

export default FormAssistant;