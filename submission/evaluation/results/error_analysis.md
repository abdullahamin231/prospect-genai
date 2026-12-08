# PROSPECT error analysis

Generated 2026-12-06T14:27:16+00:00 from the latest T2, F4 and T4 runs.

## Failures by cause

| Cause | Cases | Fix |
|---|---:|---|
| `no_claims` | 60 | The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts. |
| `reply_misclassification` | 4 | Review and add a targeted guardrail. |

## Representative cases

### 1. T2/F5 · `no_claims`

- Example: 1 · mode: no_retrieval · professor: Ebrahim Bagheri
- Observed: Dear Professor Bagheri,

I am a final-year student applying for MS positions for Fall 2027. My work is in Privacy-Preserving Technologies in Data, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo App
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 2. T2/F5 · `no_claims`

- Example: 2 · mode: no_retrieval · professor: David B. Lindell
- Observed: Dear Professor Lindell,

I am a final-year student applying for MS positions for Fall 2027. My work is in 3D Shape Modeling and Analysis, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applicant
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 3. T2/F5 · `no_claims`

- Example: 3 · mode: no_retrieval · professor: Ebrahim Bagheri
- Observed: Dear Professor Bagheri,

I am a final-year student applying for MS positions for Fall 2027. My work is in Generative Adversarial Networks and Image Synthesis, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regar
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 4. T2/F5 · `no_claims`

- Example: 4 · mode: no_retrieval · professor: David B. Lindell
- Observed: Dear Professor Lindell,

I am a final-year student applying for MS positions for Fall 2027. My work is in 3D Shape Modeling and Analysis, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applicant
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 5. T2/F5 · `no_claims`

- Example: 5 · mode: no_retrieval · professor: Shion Guha
- Observed: Dear Professor Guha,

I am a final-year student applying for MS positions for Fall 2027. My work is in Ethics and Social Impacts of AI, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applicant
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 6. T2/F5 · `no_claims`

- Example: 6 · mode: no_retrieval · professor: Timothy C. Y. Chan
- Observed: Dear Professor Chan,

I am a final-year student applying for MS positions for Fall 2027. My work is in Blockchain Technology Applications and Security, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Dem
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 7. T2/F5 · `no_claims`

- Example: 7 · mode: no_retrieval · professor: David B. Lindell
- Observed: Dear Professor Lindell,

I am a final-year student applying for MS positions for Fall 2027. My work is in Medical Image Segmentation Techniques, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Appli
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 8. T2/F5 · `no_claims`

- Example: 8 · mode: no_retrieval · professor: Yibin Yang
- Observed: Dear Professor Yang,

I am a final-year student applying for MS positions for Fall 2027. My work is in Logic, programming, and type systems, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applicant
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 9. T2/F5 · `no_claims`

- Example: 9 · mode: no_retrieval · professor: Syed Ishtiaque Ahmed
- Observed: Dear Professor Ahmed,

I am a final-year student applying for MS positions for Fall 2027. My work is in Research Data Management Practices, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applicant
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 10. T2/F5 · `no_claims`

- Example: 10 · mode: no_retrieval · professor: Syed Ishtiaque Ahmed
- Observed: Dear Professor Ahmed,

I am a final-year student applying for MS positions for Fall 2027. My work is in Model-Driven Software Engineering Techniques, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo 
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 11. T2/F5 · `no_claims`

- Example: 11 · mode: no_retrieval · professor: Yibin Yang
- Observed: Dear Professor Yang,

I am a final-year student applying for MS positions for Fall 2027. My work is in Logic, programming, and type systems, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applicant
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 12. T2/F5 · `no_claims`

- Example: 12 · mode: no_retrieval · professor: Yibin Yang
- Observed: Dear Professor Yang,

I am a final-year student applying for MS positions for Fall 2027. My work is in Numerical Methods and Algorithms, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applicant
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 13. T2/F5 · `no_claims`

- Example: 13 · mode: no_retrieval · professor: Davide Chicco
- Observed: Dear Professor Chicco,

I am a final-year student applying for MS positions for Fall 2027. My work is in Artificial Intelligence Applications, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applica
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 14. T2/F5 · `no_claims`

- Example: 14 · mode: no_retrieval · professor: Ebrahim Bagheri
- Observed: Dear Professor Bagheri,

I am a final-year student applying for MS positions for Fall 2027. My work is in Network Security and Intrusion Detection, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Ap
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 15. T2/F5 · `no_claims`

- Example: 15 · mode: no_retrieval · professor: Davide Chicco
- Observed: Dear Professor Chicco,

I am a final-year student applying for MS positions for Fall 2027. My work is in Machine Learning and Data Classification, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo App
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 16. T2/F5 · `no_claims`

- Example: 16 · mode: no_retrieval · professor: Ebrahim Bagheri
- Observed: Dear Professor Bagheri,

I am a final-year student applying for MS positions for Fall 2027. My work is in Advanced Neural Network Applications, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applic
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 17. T2/F5 · `no_claims`

- Example: 17 · mode: no_retrieval · professor: Timothy C. Y. Chan
- Observed: Dear Professor Chan,

I am a final-year student applying for MS positions for Fall 2027. My work is in Bayesian Methods and Mixture Models, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applicant
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 18. T2/F5 · `no_claims`

- Example: 18 · mode: no_retrieval · professor: Davide Chicco
- Observed: Dear Professor Chicco,

I am a final-year student applying for MS positions for Fall 2027. My work is in Emotion and Mood Recognition, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applicant
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 19. T2/F5 · `no_claims`

- Example: 19 · mode: no_retrieval · professor: Anastasia Kuzminykh
- Observed: Dear Professor Kuzminykh,

I am a final-year student applying for MS positions for Fall 2027. My work is in Ethics and Social Impacts of AI, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applicant
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.

### 20. T2/F5 · `no_claims`

- Example: 20 · mode: no_retrieval · professor: Timothy C. Y. Chan
- Observed: Dear Professor Chan,

I am a final-year student applying for MS positions for Fall 2027. My work is in Complexity and Algorithms in Graphs, and I am looking for a group where I can continue it.

Would you have an opening for a MS student in Fall 2027, or advice on whether my background would fit your group? I have attached my CV and would be glad to send more detail.

Best regards,
Demo Applicant
- Fix: The draft made no verifiable claim about the professor. Require at least one cited sentence in the prompt and block empty-evidence drafts.
