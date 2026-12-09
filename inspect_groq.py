exec(open("test_terrasense_groq.py", encoding="utf-8-sig").read().replace(
    "print(response.choices[0].message.content)",
    "print('Answer:', repr(response.choices[0].message.content))\n    print('Finish reason:', response.choices[0].finish_reason)\n    print('Usage:', response.usage)"
))
