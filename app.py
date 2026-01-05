import os
import streamlit as st
from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient
from langchain_openai import AzureOpenAIEmbeddings, AzureChatOpenAI
from langchain_community.vectorstores import AzureSearch
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import PyPDFLoader
from langchain_classic.prompts import PromptTemplate
import tempfile

# 1. SETUP & INITIALIZATION
load_dotenv()

class AzureRAGOrchestrator:
    def __init__(self):
        # Initialize Azure OpenAI Embeddings
        # Using a more recent stable API version
        self.embeddings = AzureOpenAIEmbeddings(
            azure_deployment=os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            openai_api_version="2024-02-01"
        )

        # Initialize Azure AI Search (Vector DB)
        # We use fields specifically to support standard RAG schemas
        self.vector_store = AzureSearch(
            azure_search_endpoint=os.getenv("AZURE_SEARCH_ENDPOINT"),
            azure_search_key=os.getenv("AZURE_SEARCH_KEY"),
            index_name=os.getenv("AZURE_SEARCH_INDEX_NAME"),
            embedding_function=self.embeddings.embed_query,
        )

        # Initialize LLM (The "Generator")
        self.llm = AzureChatOpenAI(
            azure_deployment=os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT"),
            api_version="2024-02-01",
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            temperature=0
        )

    def ingest_and_index(self, uploaded_file):
        """
        INGESTION PROCESS: 
        1. Save to Temp -> 2. Upload to Blob -> 3. Load & Split -> 4. Vectorize & Index
        """
        try:
            # A. Upload to Azure Blob Storage
            blob_service_client = BlobServiceClient.from_connection_string(os.getenv("AZURE_STORAGE_CONNECTION_STRING"))
            container_name = os.getenv("AZURE_STORAGE_CONTAINER")
            blob_client = blob_service_client.get_blob_client(container=container_name, blob=uploaded_file.name)
            
            uploaded_file.seek(0)
            blob_client.upload_blob(uploaded_file, overwrite=True)

            # B. Document Processing
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
                tmp_file.write(uploaded_file.getvalue())
                tmp_path = tmp_file.name

            loader = PyPDFLoader(tmp_path)
            documents = loader.load()
            
            # Chunking strategy
            text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
            chunks = text_splitter.split_documents(documents)

            # C. Update Vector DB
            self.vector_store.add_documents(documents=chunks)
            
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            return len(chunks)
        except Exception as e:
            st.error(f"Ingestion failed: {str(e)}")
            return 0

    def ask(self, query):
        """
        RETRIEVAL & GENERATION:
        1. Query -> 2. Vector Search -> 3. Context Retrieval -> 4. LLM Generation
        """
        # Retrieve relevant documents using similarity search
        # Note: Using similarity_search directly to avoid as_retriever() bug in langchain_community
        docs = self.vector_store.similarity_search(query, k=3)

        # Build context from retrieved documents
        context = "\n\n".join([doc.page_content for doc in docs])

        # Create the prompt
        template = """You are a professional assistant. Use the following context to answer the question.
        If you don't know the answer, say you don't know.

        Context: {context}

        Question: {question}

        Answer:"""

        prompt = PromptTemplate.from_template(template)
        formatted_prompt = prompt.format(context=context, question=query)

        # Get response from LLM
        response = self.llm.invoke(formatted_prompt)
        return response.content

# 2. STREAMLIT UI
st.set_page_config(page_title="Azure AI RAG", page_icon="☁️", layout="wide")
st.title("🤖 Azure Naive RAG Assistant")

if "orchestrator" not in st.session_state:
    try:
        st.session_state.orchestrator = AzureRAGOrchestrator()
    except Exception as e:
        st.error(f"Failed to initialize orchestrator. Check your .env file. Error: {e}")

# Sidebar for Ingestion
with st.sidebar:
    st.header("1. Data Ingestion")
    st.info("Upload documents to store them in Azure Blob and index them in AI Search.")
    uploaded_file = st.file_uploader("Upload a PDF", type="pdf")
    if st.button("Upload & Index"):
        if uploaded_file and "orchestrator" in st.session_state:
            with st.spinner("Processing document..."):
                num_chunks = st.session_state.orchestrator.ingest_and_index(uploaded_file)
                if num_chunks > 0:
                    st.success(f"Successfully indexed {num_chunks} chunks!")
        else:
            st.warning("Please upload a file first.")

# Main Chat Interface
st.header("2. Chat with your Data")
if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if prompt := st.chat_input("Ask a question about your uploaded documents"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        if "orchestrator" in st.session_state:
            with st.spinner("Searching and generating..."):
                response = st.session_state.orchestrator.ask(prompt)
                st.markdown(response)
                st.session_state.messages.append({"role": "assistant", "content": response})
        else:
            st.error("Orchestrator not initialized. Fix environment variables. (.env)")