import os
from dotenv import load_dotenv
from langchain_openai import AzureOpenAIEmbeddings, AzureChatOpenAI
from langchain_community.vectorstores import AzureSearch
from langchain_classic.prompts import PromptTemplate

# 1. Load your credentials (usually stored in .env for security)
load_dotenv()

class Phase3Orchestrator:
    def __init__(self):
        # Initialize Embeddings (The "Encoder")
        self.embeddings = AzureOpenAIEmbeddings(
            azure_deployment=os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        )

        # Initialize the Vector DB (Connecting to your EXISTING AI Search)
        # Using a unique index_name ensures you don't overwrite company data
        self.vector_store = AzureSearch(
            azure_search_endpoint=os.getenv("AZURE_SEARCH_ENDPOINT"),
            azure_search_key=os.getenv("AZURE_SEARCH_KEY"),
            index_name=os.getenv("AZURE_SEARCH_INDEX_NAME"),
            embedding_function=self.embeddings.embed_query,
        )

        # Initialize the LLM (The "Generator")
        self.llm = AzureChatOpenAI(
            azure_deployment=os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT"),
            temperature=0  # Keep it 0 for factual accuracy
        )

    def get_answer(self, user_question):
        # Retrieve relevant documents using similarity search
        # Note: Using similarity_search directly to avoid as_retriever() bug in langchain_community
        docs = self.vector_store.similarity_search(user_question, k=3)

        # Build context from retrieved documents
        context = "\n\n".join([doc.page_content for doc in docs])

        # Create a custom Prompt Template to guide the LLM
        template = """Use the following pieces of context to answer the question at the end.
        If you don't know the answer, just say that you don't know, don't try to make up an answer.

        Context: {context}

        Question: {question}

        Helpful Answer:"""

        prompt = PromptTemplate.from_template(template)
        formatted_prompt = prompt.format(context=context, question=user_question)

        # Get response from LLM
        response = self.llm.invoke(formatted_prompt)

        return response.content, docs

# --- Main Execution Loop ---
if __name__ == "__main__":
    orchestrator = Phase3Orchestrator()
    print("--- Phase 3 RAG System Online ---")
    
    while True:
        query = input("\nAsk your data a question (or 'exit'): ")
        if query.lower() == 'exit': break
        
        answer, sources = orchestrator.get_answer(query)
        print(f"\nAI Answer: {answer}")
        print("\nSources used:")
        for doc in sources:
            print(f"- {doc.metadata.get('source', 'Unknown Chunk')}")