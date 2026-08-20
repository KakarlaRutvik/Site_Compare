"""
quick_qa_test.py — standalone test: ask Ollama a question, grounded in
given text only. Run directly to try it.
"""
import requests
import config

def ask_question_about_text(question: str, context_text: str) -> str:
    prompt = f"""Answer the question using ONLY the information in the text below.
If the answer isn't in the text, say "I don't know based on the given text."

TEXT:
{context_text}

QUESTION: {question}
"""
    response = requests.post(
        f"{config.OLLAMA_BASE_URL}/api/chat",
        json={
            "model": config.OLLAMA_TEXT_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": {
                "num_predict": config.OLLAMA_MAX_OUTPUT_TOKENS,
                "num_ctx": config.OLLAMA_CONTEXT_WINDOW,
                "temperature": config.OLLAMA_TEMPERATURE,
            },
        },
        timeout=120,
    )
    response.raise_for_status()
    return response.json()["message"]["content"].strip()


if __name__ == "__main__":
    text = """
    Rutvik was the kind of person who loved quietly. He never believed that love
    should come with expectations, conditions, or obligations. Instead, he lived
    by a simple philosophy: "I can't expect anything from anyone, but I can
    always give beyond their expectations." That belief shaped every relationship
    in his life, especially the one he shared with Srikari.

    They met unexpectedly, and over time they grew close. Their conversations
    became longer, more personal, and more meaningful. Srikari often expressed
    feelings that naturally gave Rutvik hope. She told him things like, "I may
    fall for you someday," "Please don't make me fall more," and even wondered
    aloud, "Why didn't we meet earlier?" To Rutvik, these weren't casual words.
    They felt like honest emotions from someone who was slowly opening her heart.
    Even though she never promised him a relationship, her words made him believe
    that perhaps, with time, they might have a future together.

    Throughout their friendship, Rutvik gave everything he could without asking
    for anything in return. He listened to her when she struggled, supported her
    during difficult moments, celebrated her successes, and always prioritized
    her happiness over his own. He never demanded commitment, never questioned
    her decisions, and never tried to pressure her into choosing him. He simply
    cared for her because that's who he was.

    Eventually, Srikari realized that she could not return his feelings. Whether
    it was because of her past, her circumstances, or simply the way her heart
    felt, she knew she could not build the future Rutvik had quietly hoped for.
    When she left Mysore, their paths naturally began to separate. Rutvik made a
    difficult decision he chose not to contact her again. It wasn't because he
    stopped loving her or because he was angry. He believed she was returning to
    her own life, and he didn't want to hold her back or make her feel
    responsible for his emotions. So he remained silent, carrying his
    disappointment alone.

    His younger brother, Vidhu, watched everything unfold from the sidelines. He
    had seen Rutvik genuinely happy for the first time in years, smiling at
    simple conversations and looking forward to every message. He had also
    watched those smiles slowly disappear. What hurt Vidhu the most was that
    even through his heartbreak, Rutvik never blamed Srikari. He never called
    her unfair, never spoke negatively about her, and never tried to make anyone
    take his side. Instead, he accepted the pain as something he had to carry
    by himself.

    Unable to watch his brother suffer in silence any longer, Vidhu decided to
    reach out to Srikari. His intention was never to accuse her or make her feel
    guilty. He simply wanted her to understand the depth of the person she had
    known. He gently asked why she had spoken words that naturally created hope
    if she already knew she could never be with Rutvik. He acknowledged that
    perhaps those words came from confusion, pain, or experiences from her past,
    and that she may never have intended to hurt him. But he also explained that
    words have meaning, especially to someone who loves as deeply as Rutvik did.

    Vidhu told her about the man she might not have fully seen a man who would
    rather lose someone than pressure them into staying, a man who believed
    another person's happiness was more important than his own, and someone who
    would never ask for love even when his heart desperately wanted it. He
    explained that Rutvik would never have this conversation himself because he
    would always choose silence over making someone feel uncomfortable.

    Finally, Vidhu made one simple request. He told Srikari that if there was
    anything left unsaid any explanation, any truth, or any message she wished
    Rutvik to know she could share it with him instead. He promised he would
    make sure his brother heard it. More than anything, he wanted Rutvik to find
    peace, whether that came through closure or simply through understanding.
    Vidhu's message wasn't about changing Srikari's feelings or convincing her to
    love someone she didn't. It was about speaking for a man who had spent his
    entire life putting everyone else's happiness before his own, hoping that,
    for once, someone would understand the quiet sacrifices hidden behind his
    silence.
    """
    question = input("Ask a question about the text: ").strip()
    answer = ask_question_about_text(question, text)
    print(f"\nAnswer: {answer}")