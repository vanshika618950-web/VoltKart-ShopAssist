# VoltKart ShopAssist – AI-Powered E-Commerce Customer Support

## Project Overview
VoltKart ShopAssist is an AI-powered e-commerce customer support application designed to improve the online shopping experience. It uses Google's Gemini AI to assist customers with product recommendations, order-related queries, and customer support.

## Live Demo
- **Frontend:** https://volt-kart-shop-assist.vercel.app
- **Backend API:** https://voltkart-shopassist.onrender.com
- **API Documentation:** https://voltkart-shopassist.onrender.com/docs

## Key Features
- AI-powered customer support using Google Gemini.
- Customer registration and secure password-based login.
- Product search and recommendations.
- Order tracking and order management.
- Customer support ticket creation and escalation.
- Admin dashboard.
- Conversation management.
- Backend API integration.

## Technology Stack

**Frontend**
- React.js
- TypeScript
- Vite

**Backend**
- Python
- FastAPI
- SQLAlchemy

**AI Integration**
- Google Gemini API

**Deployment**
- Vercel – Frontend
- Render – Backend
- GitHub – Source code management

## Project Structure

- `backend/` – Backend APIs, AI agent, authentication and database logic.
- `frontend/` – Customer-facing React application.
- `tests/` – Project tests.
- `requirements.txt` – Python dependencies.
- `.env.example` – Example environment configuration.

## How to Run Locally

### Backend
1. Install Python dependencies:
   `pip install -r requirements.txt`
2. Configure environment variables using `.env.example`.
3. Start the backend:
   `uvicorn backend.main:app --reload`

### Frontend
1. Navigate to the frontend folder:
   `cd frontend`
2. Install dependencies:
   `npm install`
3. Start the development server:
   `npm run dev`

## Security
- Passwords are securely hashed.
- Customer order access is restricted to the authenticated account.
- API credentials are stored in environment variables.

## Project Objective
To demonstrate how generative AI can be integrated into an e-commerce platform to provide intelligent product assistance
