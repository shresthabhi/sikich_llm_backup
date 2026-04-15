# AI Question Answering

## TL;DR
The Sikich Assistant provides two modes for AI question answering: "Simple Q&A" for quick, direct questions, and a more thorough "Agent Mode" for complex, multi-step inquiries. Both modes find relevant information within your documents to generate accurate, cited answers, with answers appearing in real-time, word by word.

## Why This Matters
The ability to ask natural language questions and receive precise, cited answers directly from your document repository is a cornerstone of the Sikich Assistant. It dramatically reduces the time and effort spent searching for information, enabling faster decision-making, improving productivity, and unlocking the value hidden within your unstructured data. It transforms a collection of documents into a responsive knowledge base.

## What Can Go Wrong
-   **Irrelevant Answers:** If the question is poorly phrased, or if the documents lack the necessary information, the AI might provide answers that are not directly relevant.
-   **Hallucinations/Inaccuracies:** While rare, the AI might generate plausible-sounding but incorrect information if its confidence in the source material is low or if it misinterprets context.
-   **Incomplete Answers:** If the system cannot find all parts of an answer within the available documents, the response might be incomplete.
-   **Slow Response Times:** Complex questions, particularly in Agent Mode, might take longer to process, leading to delays in receiving an answer.
-   **Cancellation Issues:** Occasionally, the cancellation process might not be instantaneous, or an answer might continue to stream for a short period after cancellation.
-   **Misinterpretation of Nuance:** AI might sometimes struggle with highly nuanced questions or sarcasm, leading to literal interpretations that miss the user's true intent.

## Two Modes of Question Answering

The Sikich Assistant offers two distinct modes for interacting with its AI-powered question-answering capabilities:

### 1. Simple Q&A (Fast and Direct)

*   **How it works:** This mode is designed for straightforward questions that can be answered directly from the content of your documents. You ask a question, and the AI quickly scans the relevant parts of your document library to formulate an answer.
*   **Best for:** "What is X?", "When did Y happen?", "Who is responsible for Z?", or "Summarize this topic."
*   **Speed:** Generally provides very fast responses, often within seconds, as it focuses on direct information retrieval and synthesis.

### 2. Agent Mode (Thorough and Multi-step)

*   **How it works:** For more complex inquiries that might require multiple steps, logical reasoning, or the use of specialized tools, Agent Mode takes over. In this mode, the AI acts as an intelligent agent, first formulating a plan, then executing a series of actions (like searching different parts of the knowledge base, analyzing specific document sections, or using external capabilities) to arrive at a comprehensive answer.
*   **Best for:** "Compare the pros and cons of A and B across these documents," "Generate a summary of project risks and suggest mitigation strategies based on past reports," or "Find all instances of X and analyze their impact."
*   **Speed:** While more thorough, it can take longer than Simple Q&A due to the multi-step reasoning and tool usage involved.
*(See: [AI Agent Mode](../processes/ai_agent_mode.md) for more details)*

## How it finds relevant info and generates cited answers

Regardless of the mode, the process for generating an answer typically involves:

1.  **Understanding the Query:** The AI interprets your natural language question, identifying keywords, concepts, and the intent behind your inquiry.
2.  **Retrieving Relevant Documents/Chunks:** The system intelligently searches across your entire document repository, not just for keywords, but for contextually relevant sections (chunks) that are most likely to contain the answer. This is powered by advanced search techniques like hybrid search, query rewriting and re-ranking.
3.  **Synthesizing the Answer:** The AI then processes the retrieved information, synthesizes it into a coherent answer, and ensures accuracy by cross-referencing within the found content.
4.  **Citing Sources:** Crucially, the system provides citations, indicating which specific documents and even which sections of those documents were used to formulate each part of the answer. This allows you to verify the information and explore the original context.

## Streaming (answer appears word by word)

To provide a more interactive and dynamic user experience, answers are streamed. This means that instead of waiting for the entire answer to be generated, you will see the AI's response appear word by word, or sentence by sentence, in real-time. This gives you immediate feedback and allows you to start reading the answer as it's being formed.

## How to cancel mid-stream

If you realize your question was incomplete, or you no longer need the answer, you can cancel the AI's generation process at any point while it's streaming. A "Cancel" button or similar interface control will be available, allowing you to stop the current AI activity and immediately regain control.

## The thinking process display (shows user the AI's reasoning)

Especially in Agent Mode, the system can display the AI's "thinking process." This is a visual or textual representation of the steps the AI is taking to answer your question. It might show:
-   The initial interpretation of your query.
-   The plan it formulated (e.g., "First, I will search for X, then I will summarize Y").
-   Which tools it decided to use (e.g., "Using the document search tool...").
-   Intermediate results from its steps.

**Purpose:** This transparency helps users understand how the AI arrived at its answer, builds trust, and can even help users refine their questions for better results in the future. It demystifies the AI's operations, showing it's not a black box but a logical problem-solver.