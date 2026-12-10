# 🌿 HennaFlow

### From messy DMs to meaningful automation.

## 🌱 The Story Behind HennaFlow

It all started with a simple message:

> "Hi! How much do you charge for henna? I'm having a party next weekend, probably around 10 people. Are you available?"

As a henna artist, messages like these are nothing new to me. But behind every seemingly simple inquiry is a surprisingly long list of things to figure out.

What kind of event is it? How many people are getting henna? Where is it located? Am I available? How much should I charge? Did the customer actually confirm?

Now imagine managing all of that while pursuing a master's degree, working, keeping up with assignments, and running a small business.

Somewhere between switching between Instagram DMs, calendars, calculators, and customer conversations, I found myself wondering:

**What if I could automate the administrative side of being a henna artist without losing the personal side of it?**

And that's how HennaFlow came to life.

---

## ✨ What is HennaFlow?

HennaFlow is an AI-assisted, human-in-the-loop inquiry-to-booking management system that transforms unstructured customer messages into organized, actionable booking information.

Rather than replacing the artist, it acts as a digital assistant that handles repetitive administrative tasks while leaving important business decisions in human hands.

This project was developed as part of my **Robotic Process Automation coursework at The University of Texas at Dallas**, bringing together my interests in technology, artificial intelligence, business analytics, creativity, and entrepreneurship.

The idea is simple: spend less time managing bookings and more time creating art.

---

## 🔗 Try It Yourself

### [🌿 Explore HennaFlow — Live Application](https://hennaflow.streamlit.app/)

No downloads or installations required!

Try pasting a fictional customer inquiry, extracting information with AI, generating a quote, checking availability, and walking through the booking approval process.

> **A little note:** HennaFlow is an academic demonstration. Please use fictional customer information when testing the application.

---

## 💭 The Problem & Solution

| The everyday struggle | How HennaFlow helps |
|---|---|
| Unstructured customer messages | AI-assisted information extraction |
| Incomplete booking inquiries | Missing information detection |
| Repetitive follow-up conversations | Follow-up message drafting |
| Manual pricing calculations | Rule-based quote generation |
| Overlapping appointments | Availability and conflict detection |
| Travel between appointments | Travel buffer validation |
| Unclear booking confirmations | Human approval workflow |
| Lack of process visibility | Monitoring and audit logs |

Individually, these tasks might only take a few minutes. Together, they create a repetitive workflow that takes time away from the actual business.

---

## ⚙️ How It Works

```mermaid
flowchart TD
    A[Customer Inquiry] --> B[AI-Assisted Information Extraction]
    B --> C[Artist Reviews Information]
    C --> D{Information Complete?}
    D -->|No| E[Draft Follow-up Message]
    E --> C
    D -->|Yes| F[Generate Quote and Check Availability]
    F --> G[Human Review and Approval]
    G --> H[Customer Acceptance]
    H --> I[Final Availability Check]
    I --> J[Booking Confirmation]
    J --> K[Calendar and Audit Log]
```

AI helps understand the message. Business rules handle the calculations. The artist makes the final decision.

---

## 🪄 Give It a Try

Not sure where to start? Copy this fictional customer inquiry into HennaFlow:

> Hi! My name is Maya. I'm planning a birthday party in Frisco on December 21, 2026, from 3 PM to 6 PM. Around 12 people would like simple henna designs. Could you let me know your pricing and availability?

Select **Extract with AI** and watch an unstructured customer message turn into structured booking information.

Review the extracted details, address any missing information, and continue through the booking workflow.

No automatic booking. No AI-generated pricing decisions. Just a little less administrative work.

---

## 🖥️ Key Features

| Feature | Description |
|---|---|
| 📊 Dashboard | Central overview of inquiries and bookings |
| 💌 New Inquiry | AI extraction, information validation, and quote generation |
| 📅 Bookings & Calendar | Appointment management, conflict detection, and scheduling |
| 💰 Rule-Based Pricing | Consistent quotations using predefined business rules |
| 🤝 Human Approval | Artist-controlled booking decisions |
| 🛡️ Monitoring & Controls | Audit logs, AI usage limits, and emergency off switch |

---

## 🧠 Where AI Ends and Human Judgment Begins

One of the most important decisions I made while designing HennaFlow was deciding what AI should **not** be allowed to do.

| AI can assist with | AI cannot decide |
|---|---|
| Understanding customer messages | Final pricing |
| Extracting inquiry details | Discounts |
| Identifying missing information | Artist availability |
| Supporting the inquiry workflow | Booking approvals |

The application also includes safeguards such as prompt injection protection measures, backend validation, manual entry fallback, AI request limits, and audit logging.

Because sometimes, the best use of AI is knowing when not to use it.

---

## 🛠️ Built With

| Technology | Purpose |
|---|---|
| Python | Backend logic and workflow automation |
| Streamlit | Interactive web application |
| Google Gemini API | AI-assisted inquiry extraction |
| SQLite | Application data management |
| Pytest | Automated testing |
| Git & GitHub | Version control |
| Streamlit Community Cloud | Application deployment |
| Claude Code | AI-assisted development |

---

## 🧪 Testing & Evaluation

Building the application was only one part of this project. Understanding how it behaves when things go wrong was just as important.

| Testing Milestone | Result |
|---|---:|
| Automated Tests Passed | 147 |
| Automated Tests Failed | 0 |
| Live AI Evaluation Scenarios | 12 |

Testing covered incomplete inquiries, ambiguous dates and times, scheduling conflicts, approval bypass attempts, prompt injection, AI failures, and emergency automation controls.

For more information:

- [System Design & Architecture](DESIGN.md)
- [Testing & Evaluation Results](EVALUATION.md)
- [AI-Assisted Development Guidelines](CLAUDE.md)

---

## 🚀 Running HennaFlow Locally

### 1. Clone the repository

```bash
git clone https://github.com/shreya-jadav/HennaFlow.git
cd HennaFlow
```

### 2. Set up the environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

For Windows, activate the environment using:

```bash
.venv\Scripts\activate
```

### 3. Configure the Gemini API

Generate an API key through [Google AI Studio](https://aistudio.google.com/apikey).

Create `.streamlit/secrets.toml` and add:

```toml
GEMINI_API_KEY = "your_api_key_here"
```

Never commit your API key to GitHub.

### 4. Launch the application

```bash
streamlit run app.py
```

### 5. Run automated tests

```bash
python -m pytest -v
```

Or skip the setup and explore the [live application](https://hennaflow.streamlit.app/).

---

## 🌎 Beyond Henna

Although HennaFlow was inspired by my own experience as a henna artist, the underlying problem isn't exclusive to the henna industry.

Makeup artists, photographers, nail technicians, event decorators, and other independent service providers often face similar challenges.

With customized business rules, the same approach could potentially support a variety of small service-based businesses.

It started with something personal but has the potential to solve a much broader problem.

---

## 🔮 What's Next?

- [ ] Instagram and WhatsApp inquiry integration
- [ ] Google Calendar synchronization
- [ ] Automated appointment reminders
- [ ] Customer-facing booking portal
- [ ] Digital invoices and deposit management
- [ ] Business performance analytics
- [ ] Secure authentication and persistent cloud storage

HennaFlow is currently an academic prototype rather than a production-ready booking platform. The public demo uses synthetic data, may share application state between visitors, and is subject to AI usage and cloud storage limitations.

---

## 🎓 What This Project Taught Me

Before working on HennaFlow, I thought automation was mostly about making a process faster.

But building this project made me realize that good automation is also about understanding the process, recognizing where things can go wrong, and deciding which decisions should remain with people.

Using Claude Code as an AI-assisted development tool allowed me to explore iterative development while focusing on business requirements, workflow design, human oversight, and testing.

It also gave me the opportunity to bring together two parts of my life that might seem completely unrelated: technology and henna.

And somewhere along the way, a graduate school assignment turned into something that felt a little more personal.

---

## 👩🏻‍💻 Meet the Creator

### Shreya Jadav

MS Business Analytics & Artificial Intelligence**  
BS Computer Science**  
The University of Texas at Dallas

Graduate student, henna artist, creative thinker, and someone who probably has way too many tabs open while working on a project.

[![GitHub](https://img.shields.io/badge/GitHub-shreya--jadav-181717?style=for-the-badge&logo=github)](https://github.com/shreya-jadav)

[![Instagram](https://img.shields.io/badge/Instagram-Henna%20by%20Shreya-E4405F?style=for-the-badge&logo=instagram&logoColor=white)](https://www.instagram.com/hennabyshreya_/)






