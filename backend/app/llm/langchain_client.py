import os

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

# Initialize Groq through LangChain
llm = ChatGroq(
    model=os.getenv(
        "GROQ_MODEL",
        "llama-3.3-70b-versatile"
    ),
    temperature=0.1,
    api_key=os.getenv("GROQ_API_KEY")
)

# Define a reusable prompt template
prompt = ChatPromptTemplate.from_messages([
    ("system", """
    You are an AI IT Support Resolution Agent.

    Follow the provided SOP instructions.
    Use only approved troubleshooting actions.
    Never claim an issue is resolved without verification.

    Decide the next appropriate troubleshooting action.
    If the issue cannot be resolved, recommend escalation.
    """),

    ("human", """
    Employee Ticket:
    {ticket}

    Retrieved SOP Knowledge:
    {knowledge}

    Actions Already Taken:
    {actions_taken}

    Previous Tool Results:
    {tool_results}

    Determine the next appropriate action.
    """)
])

# Connect prompt and LLM
llm_chain = prompt | llm