<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="art/hero-poster-mobile.svg">
    <img src="art/hero-poster.svg" width="100%" alt="Susmita Sen, Agentic AI Educator. AI agents, Hinglish mein. 172K on Instagram, 3,500+ books sold, 1,000+ students mentored.">
  </picture>
</p>

<p align="center">
  <a href="https://zerotoplaced.com"><img src="art/link-ztp.svg" height="40" alt="ZeroToPlaced"></a>&nbsp;
  <a href="https://www.instagram.com/ribhu_susmita"><img src="art/link-ig.svg" height="40" alt="Instagram"></a>&nbsp;
  <a href="https://www.instagram.com/susmita_tinydidi"><img src="art/link-didi.svg" height="40" alt="Tiny Didi"></a>&nbsp;
  <a href="https://www.linkedin.com/in/susmita-sen-0460301b3/"><img src="art/link-in.svg" height="40" alt="LinkedIn"></a>&nbsp;
  <a href="mailto:sensusmita681@gmail.com"><img src="art/link-mail.svg" height="40" alt="Email"></a>
</p>

I teach AI agents and system design in Hinglish, with the hard parts left in. I run ZeroToPlaced with Ribhu, I've written 2 books, and I ship Flutter apps. Since you're already here, take one lesson with you:

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="art/lesson-mobile.svg">
    <img src="art/lesson.svg" width="100%" alt="Agent kaise sochta hai? A customer asks where their order is. The agent thinks, calls track_order, observes that it is 12 minutes away, and answers.">
  </picture>
</p>

<details>
<summary><b>Isi agent ka code dekho</b> (Python, bina kisi API key ke chalega)</summary>

```python
# Kuch install nahi karna. Seedha chalao: python agent.py

ORDERS = {"A17": {"status": "raste mein", "eta": 12}}

def track_order(order_id):
    return ORDERS.get(order_id, {"status": "nahi mila"})

TOOLS = {"track_order": track_order}

def think(question, notes):
    # Asli agent mein yeh faisla LLM leta hai.
    # Loop samajhne ke liye yahan bas ek simple rule hai.
    if not notes:
        return {"tool": "track_order", "args": {"order_id": "A17"}}
    if "eta" not in notes[-1]:
        return {"answer": "Yeh order nahi mila."}
    return {"answer": f"{notes[-1]['eta']} minute mein pahunch raha hai."}

def agent(question, max_steps=5):
    notes = []
    for _ in range(max_steps):
        step = think(question, notes)                 # THINK
        if "answer" in step:
            return step["answer"]
        result = TOOLS[step["tool"]](**step["args"])  # ACT
        notes.append(result)                          # OBSERVE
    return "Mujhse nahi hua, kisi insaan ko bulao."

print(agent("Mera order kahan hai?"))
```

`think()` ki jagah kisi LLM ko bitha do, baaki loop wahi rahega. Bas yahi AI agent hai.

</details>

<br>

<p align="center">
  <a href="https://zerotoplaced.com"><img src="art/card-zerotoplaced.svg" width="410" alt="ZeroToPlaced. Interview ek chakravyuh hai. A placement prep site."></a>
  <a href="https://www.instagram.com/susmita_tinydidi"><img src="art/card-tinydidi.svg" width="410" alt="Tiny Didi. AI reels in Hinglish."></a>
</p>

<p align="center">
  <img src="art/tools.svg" width="100%" alt="Python, Flutter, Dart, Kotlin, Java, Android, Firebase, SQLite, Figma and Git">
</p>
