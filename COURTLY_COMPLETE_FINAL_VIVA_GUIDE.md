# Courtly — Complete Final Viva Guide

This guide uses the implementation and test evidence in the merged checkout. It does not claim authoritative Pakistani-law coverage or a complete evaluator result. **Roman Urdu** answers are written in Latin script.

## Project objective and educational scope

**1. What is Courtly?**  
**English:** Courtly is an AI-supported virtual courtroom for practising business-law advocacy.  
**Roman Urdu:** Courtly business law advocacy ki practice ke liye AI-supported virtual courtroom hai.

**2. What problem does the project address?**  
**English:** Students need a repeatable place to practise hearings, evidence, witnesses, and feedback.  
**Roman Urdu:** Students ko hearings, evidence, witnesses aur feedback ki baar baar practice ke liye jagah chahiye.

**3. Who is the intended user?**  
**English:** Law students, aspiring advocates, and educators are the intended users.  
**Roman Urdu:** Is ke users law students, naye advocates aur educators hain.

**4. What is the learning goal of the Nova case?**  
**English:** It teaches students to separate agreed facts, disputed causation, and unsupported loss.  
**Roman Urdu:** Yeh case agreed facts, disputed causation aur unsupported loss ko alag rakhna sikhata hai.

**5. Is Nova Systems v. Solis Logistics a real lawsuit?**  
**English:** No. It is a fictional teaching case in the project data.  
**Roman Urdu:** Nahi. Yeh project data mein fictional teaching case hai.

**6. What business-law subject does the sample hearing practise?**  
**English:** It practises a fictional commercial freight-contract dispute.  
**Roman Urdu:** Yeh fictional commercial freight contract dispute ki practice karwata hai.

**7. Is Courtly a lawyer or legal advice service?**  
**English:** No. It is a practice tool and its outputs need human review.  
**Roman Urdu:** Nahi. Yeh practice tool hai aur is ke jawab insani review mangte hain.

**8. Why use a fictional case?**  
**English:** A fictional case allows safe practice without exposing a real client's matter.  
**Roman Urdu:** Fictional case se real client ka maamla zahir kiye baghair practice hoti hai.

**9. What can students practise in Courtly?**  
**English:** They can make submissions, present exhibits, question witnesses, and respond to procedure.  
**Roman Urdu:** Woh submissions, exhibits, witness questions aur procedure ka jawab practice kar sakte hain.

**10. What is the main academic outcome?**  
**English:** Students receive criterion-based advocacy feedback tied to their saved hearing evidence.  
**Roman Urdu:** Students ko unki saved hearing evidence se judi criterion-based feedback milti hai.

## Application architecture and web stack

**11. What is the high-level architecture?**  
**English:** A Next.js frontend calls a FastAPI backend, which stores application and hearing data.  
**Roman Urdu:** Next.js frontend FastAPI backend ko call karta hai, jo app aur hearing data save karta hai.

**12. What does the frontend do?**  
**English:** It renders routes, courtroom controls, account pages, reports, charts, and device interfaces.  
**Roman Urdu:** Frontend routes, courtroom controls, account pages, reports, charts aur device interface dikhata hai.

**13. What does the backend do?**  
**English:** It authenticates users, owns hearing rules, calls AI services, and persists validated results.  
**Roman Urdu:** Backend users ko authenticate karta, hearing rules chalata, AI call karta aur validated results save karta hai.

**14. Which frontend framework is used?**  
**English:** The project uses Next.js with React and TypeScript.  
**Roman Urdu:** Project Next.js, React aur TypeScript use karta hai.

**15. Which backend framework is used?**  
**English:** The API is built with FastAPI and Python.  
**Roman Urdu:** API FastAPI aur Python mein bani hai.

**16. What is the role of an API service module in the frontend?**  
**English:** It centralizes requests and maps backend responses into frontend types.  
**Roman Urdu:** Yeh requests ko aik jagah rakhta aur backend responses ko frontend types mein map karta hai.

**17. Why keep application state in a store?**  
**English:** Shared state helps pages coordinate the signed-in user and active hearing.  
**Roman Urdu:** Shared state pages ko signed-in user aur active hearing coordinate karne mein madad deti hai.

**18. What does the dashboard show?**  
**English:** It shows practice entry points, cases, and account-related learning information.  
**Roman Urdu:** Dashboard practice ke raste, cases aur account se mutalliq learning maloomat dikhata hai.

**19. Name several student routes.**  
**English:** Dashboard, history, progress, performance, certificates, profile, subscription, and courtroom are implemented routes.  
**Roman Urdu:** Dashboard, history, progress, performance, certificates, profile, subscription aur courtroom routes maujood hain.

**20. What is the purpose of the performance page?**  
**English:** It presents a saved report, criteria, evidence, recommendations, and assessment coverage.  
**Roman Urdu:** Performance page saved report, criteria, evidence, recommendations aur assessment coverage dikhata hai.

**21. What do frontend adapters do?**  
**English:** They translate backend field names and report structures into UI-friendly values.  
**Roman Urdu:** Adapters backend fields aur report structures ko UI ke liye munasib values mein badalte hain.

**22. Why does the application have separate routes for reports and history?**  
**English:** History lists prior hearings; performance shows a selected hearing's detailed assessment.  
**Roman Urdu:** History purani hearings dikhati hai; performance aik hearing ki tafseeli assessment dikhata hai.

## APIs, database, authentication, and authorization

**23. What is an API?**  
**English:** An API is a defined interface through which the frontend requests backend operations.  
**Roman Urdu:** API woh tay-shuda interface hai jisse frontend backend se kaam karwata hai.

**24. What does REST-style routing mean here?**  
**English:** Routes use HTTP methods and resource paths for actions such as reading a session or saving a turn.  
**Roman Urdu:** Routes HTTP methods aur resource paths se session parhna ya turn save karna jaisay kaam karte hain.

**25. What database is used for the local demonstration?**  
**English:** The configured demo application and RAG stores use SQLite.  
**Roman Urdu:** Configured demo application aur RAG stores SQLite use karte hain.

**26. Why is RAG data in a separate database?**  
**English:** It separates document chunks and embeddings from account and hearing records.  
**Roman Urdu:** Is se document chunks aur embeddings account aur hearing records se alag rehte hain.

**27. What is a database table?**  
**English:** A table stores records of one kind, such as users, sessions, turns, or scores.  
**Roman Urdu:** Table aik qisam ka data rakhti hai, jaise users, sessions, turns ya scores.

**28. What is a foreign key?**  
**English:** It links a record to a valid related record, such as a turn to its session.  
**Roman Urdu:** Foreign key record ko doosray valid record se jorti hai, jaise turn ko session se.

**29. How does a user register?**  
**English:** The API validates registration, hashes the password, stores the account, and initializes progress.  
**Roman Urdu:** API registration validate karke password hash karta, account save aur progress initialize karta hai.

**30. How are passwords stored?**  
**English:** The backend stores an Argon2 password hash rather than the original password.  
**Roman Urdu:** Backend asal password ke bajaye Argon2 hash save karta hai.

**31. How does login work?**  
**English:** The backend verifies the password and returns a signed bearer token.  
**Roman Urdu:** Backend password verify karke signed bearer token deta hai.

**32. What is a bearer token used for?**  
**English:** It lets an authenticated request prove the current account identity.  
**Roman Urdu:** Is token se authenticated request current account ki pehchan sabit karti hai.

**33. What does authorization check?**  
**English:** Authorization checks whether this user may perform the requested action.  
**Roman Urdu:** Authorization check karti hai ke yeh user requested action kar sakta hai ya nahi.

**34. How is admin access protected?**  
**English:** Admin routes require an authenticated account with the administrator role.  
**Roman Urdu:** Admin routes ke liye authenticated administrator role zaroori hai.

**35. How are hearing records isolated?**  
**English:** Backend ownership checks restrict sessions, reports, and account data to their owner.  
**Roman Urdu:** Backend ownership checks session, report aur account data ko us ke owner tak mehdood rakhte hain.

**36. What happens if a token expires?**  
**English:** The application handles authentication failure and asks the user to sign in again.  
**Roman Urdu:** Authentication fail ho to app user se dobara sign-in karwata hai.

**37. Why should passwords and tokens not be shown in a demo?**  
**English:** They are private authentication secrets and must not appear on screen or in reports.  
**Roman Urdu:** Yeh private authentication secrets hain; screen ya reports mein nahi dikhane chahiye.

## Subscriptions, administration, and academic records

**38. What is the Free entitlement?**  
**English:** Free accounts can access Levels 1 and 2 independently.  
**Roman Urdu:** Free accounts Level 1 aur 2 alag alag access kar sakte hain.

**39. What does an active Pro entitlement permit?**  
**English:** Pro permits access to Levels 1 through 5 without sequential score unlocking.  
**Roman Urdu:** Pro Level 1 se 5 tak access deta hai; sequential score unlocking lazmi nahi.

**40. Is online payment enabled?**  
**English:** No payment provider is configured in this demonstration.  
**Roman Urdu:** Is demonstration mein payment provider configured nahi hai.

**41. Who can assign a subscription?**  
**English:** The protected admin subscription route allows an administrator to assign an entitlement.  
**Roman Urdu:** Protected admin subscription route se administrator entitlement assign kar sakta hai.

**42. How is a Pro duration controlled?**  
**English:** An admin assignment can use a finite number of active days.  
**Roman Urdu:** Admin assignment mein active days ki finite muddat di ja sakti hai.

**43. Can a guest claim a certificate?**  
**English:** No. Guest practice does not issue certificates.  
**Roman Urdu:** Nahi. Guest practice par certificate issue nahi hota.

**44. What are the certificate requirements?**  
**English:** The account must pass all five levels and have an average score of at least 90.  
**Roman Urdu:** Account ko paanchon levels pass aur kam az kam 90 average score chahiye.

**45. How does the system prevent duplicate certificates?**  
**English:** It checks for an existing user certificate and enforces uniqueness in persistence.  
**Roman Urdu:** System pehle existing certificate dekhta aur database uniqueness se duplicate rokta hai.

**46. Can an early hearing award academic progress?**  
**English:** An early or incomplete evaluation must not grant a passed level.  
**Roman Urdu:** Early ya incomplete evaluation se passed level nahi milna chahiye.

**47. What information does the admin dashboard aggregate?**  
**English:** It reports user, subscription, hearing, certificate, and evaluation-status counts.  
**Roman Urdu:** Admin dashboard users, subscriptions, hearings, certificates aur evaluation status ke counts dikhata hai.

**48. Why should an existing student not be promoted casually to admin?**  
**English:** Admin access exposes management functions, so use an explicitly approved account.  
**Roman Urdu:** Admin access management functions deta hai, is liye sirf approved account use karein.

## Ollama, Qwen, and multi-role AI

**49. What is Ollama used for?**  
**English:** Ollama runs the selected language model through a local service.  
**Roman Urdu:** Ollama selected language model ko local service par chalata hai.

**50. Which model is currently selected for the presentation?**  
**English:** `qwen2.5:3b` is selected for the courtroom roles and evaluator fallback.  
**Roman Urdu:** Courtroom roles aur evaluator fallback ke liye `qwen2.5:3b` selected hai.

**51. What does “3B” mean?**  
**English:** It refers approximately to three billion model parameters.  
**Roman Urdu:** Is ka matlab taqreeban teen billion model parameters hain.

**52. Is a larger model always better?**  
**English:** No. Quality, speed, reliability, and available memory all matter.  
**Roman Urdu:** Nahi. Quality, speed, reliability aur available memory sab aham hain.

**53. Why was 7B not selected?**  
**English:** It hit the memory safety limit before finishing an evaluator benchmark scenario.  
**Roman Urdu:** Evaluator benchmark mukammal karne se pehle 7B memory safety limit tak pohanch gaya.

**54. What are Courtly's AI roles?**  
**English:** The roles include Judge, Opposing Counsel, Witness, AI Client, and Evaluator.  
**Roman Urdu:** Roles mein Judge, Opposing Counsel, Witness, AI Client aur Evaluator shamil hain.

**55. Why separate AI roles?**  
**English:** Role-specific services can use different instructions and controlled context.  
**Roman Urdu:** Har role ko us ki apni instructions aur controlled context diya ja sakta hai.

**56. What is prompt engineering?**  
**English:** It means structuring instructions and context so the model understands its task.  
**Roman Urdu:** Is ka matlab instructions aur context ko is tarah banana hai ke model task samjhe.

**57. Does a good prompt guarantee a correct answer?**  
**English:** No. The model can still omit facts or generate unsupported explanations.  
**Roman Urdu:** Nahi. Model phir bhi facts chhor sakta ya unsupported explanation de sakta hai.

**58. What does context management do?**  
**English:** It provides the role with relevant case facts and saved hearing context.  
**Roman Urdu:** Context management role ko relevant case facts aur saved hearing context deta hai.

**59. Why should a witness stay within a knowledge boundary?**  
**English:** It reduces invented testimony beyond the witness's supplied background.  
**Roman Urdu:** Is se witness apne supplied background se bahar invented testimony kam deta hai.

**60. How does the AI Client differ from a public witness?**  
**English:** Client consultation is private preparation and is stored separately from public hearing turns.  
**Roman Urdu:** Client consultation private preparation hai aur public hearing turns se alag save hoti hai.

**61. How does Courtly handle model output in a report?**  
**English:** The backend validates structure, criterion IDs, evidence references, and score bounds.  
**Roman Urdu:** Backend structure, criterion IDs, evidence references aur score limits validate karta hai.

**62. Does exact evidence matching prove the explanation is semantically correct?**  
**English:** No. A real saved quote can still be paired with an overstated explanation.  
**Roman Urdu:** Nahi. Asal saved quote ke saath bhi barha charha kar explanation aa sakti hai.

**63. Why is the 3B evaluation described as imperfect?**  
**English:** Coverage varied between runs and one explanation exceeded what its evidence supported.  
**Roman Urdu:** Runs mein coverage badli aur aik explanation evidence se zyada claim kar gayi.

## Retrieval-augmented generation and embeddings

**64. What is RAG?**  
**English:** Retrieval-augmented generation finds relevant passages and supplies them as model context.  
**Roman Urdu:** RAG relevant passages dhoond kar unhein model ke context mein deta hai.

**65. Why use RAG in Courtly?**  
**English:** It can ground supported role responses in stored educational material.  
**Roman Urdu:** Yeh supported role responses ko stored educational material se jor sakta hai.

**66. What is an embedding?**  
**English:** An embedding represents text as a numeric vector for similarity comparison.  
**Roman Urdu:** Embedding text ko numeric vector mein badalta hai taa-ke similarity compare ho.

**67. What does E5 do?**  
**English:** The local multilingual E5 model creates semantic text embeddings.  
**Roman Urdu:** Local multilingual E5 model semantic text embeddings banata hai.

**68. What is ONNX Runtime used for?**  
**English:** It runs the locally packaged embedding model in the configured runtime.  
**Roman Urdu:** ONNX Runtime locally packaged embedding model chalata hai.

**69. What is a vector store?**  
**English:** It stores text chunks with vectors and metadata for retrieval.  
**Roman Urdu:** Vector store text chunks, vectors aur metadata retrieval ke liye save karta hai.

**70. What database backs Courtly's local vector store?**  
**English:** The current local vector store uses SQLite tables for documents and chunks.  
**Roman Urdu:** Current local vector store documents aur chunks ke liye SQLite tables use karta hai.

**71. What is chunking?**  
**English:** Chunking splits a document into smaller passages that fit retrieval and context limits.  
**Roman Urdu:** Chunking document ko chhotay passages mein todti hai jo retrieval aur context mein fit hon.

**72. Why overlap adjacent chunks?**  
**English:** Overlap can preserve a sentence or idea that crosses a chunk boundary.  
**Roman Urdu:** Overlap se chunk boundary par tootne wala sentence ya idea bach sakta hai.

**73. What chunk size is configured by default?**  
**English:** The RAG configuration targets about 800 characters with 100 characters of overlap.  
**Roman Urdu:** Default RAG setting taqreeban 800 characters aur 100 characters overlap rakhti hai.

**74. What is cosine similarity?**  
**English:** It compares vector direction to estimate how semantically related two texts are.  
**Roman Urdu:** Yeh vectors ki direction compare karke texts ki semantic similarity ka andaza deti hai.

**75. Why combine semantic and lexical retrieval?**  
**English:** Semantic search finds paraphrases; lexical matching can preserve exact legal terms.  
**Roman Urdu:** Semantic search paraphrases dhoondta hai; lexical matching exact legal terms pakar sakti hai.

**76. Does retrieved context become a verified legal authority?**  
**English:** No. Retrieval cannot upgrade an unverified source into an authoritative one.  
**Roman Urdu:** Nahi. Retrieval unverified source ko authoritative nahi bana sakti.

**77. What is the current legal-source limitation?**  
**English:** The index has 12 synthetic notes and one restricted comparative article, but no verified Pakistani primary-law coverage.  
**Roman Urdu:** Index mein 12 synthetic notes aur aik restricted comparative article hain, magar verified Pakistani primary law nahi.

**78. What does source metadata contribute?**  
**English:** It helps identify provenance, jurisdiction, and source type during retrieval and review.  
**Roman Urdu:** Metadata retrieval aur review mein source, jurisdiction aur source type samajhne mein madad deta hai.

## Microphone, Faster-Whisper, and text-to-speech

**79. What is speech-to-text?**  
**English:** It converts recorded speech into editable text.  
**Roman Urdu:** Speech-to-text record ki hui awaaz ko editable text mein badalta hai.

**80. Which speech recognizer is configured?**  
**English:** Courtly uses Faster-Whisper with the `base.en` model for English transcription.  
**Roman Urdu:** Courtly English transcription ke liye Faster-Whisper ka `base.en` model use karta hai.

**81. Where does Faster-Whisper run in this setup?**  
**English:** It is configured for local CPU inference with int8 computation.  
**Roman Urdu:** Is setup mein yeh local CPU par int8 computation se chalta hai.

**82. Why is typed input still available?**  
**English:** It provides a reliable path if permission, capture, or recognition fails.  
**Roman Urdu:** Permission, recording ya recognition fail ho to typed input reliable raasta deta hai.

**83. Is a transcript submitted automatically?**  
**English:** The student can review and edit the draft before explicitly submitting it.  
**Roman Urdu:** Student draft ko review aur edit karke phir khud submit kar sakta hai.

**84. How does the app reduce duplicate speech submissions?**  
**English:** Segment revisions and adjacent transcript text are deduplicated before submission.  
**Roman Urdu:** Submit se pehle segment revisions aur qareebi transcript text deduplicate hota hai.

**85. What happened in the overnight Whisper runtime check?**  
**English:** A synthetic tone correctly produced a no-English-speech response; no spoken transcript was verified.  
**Roman Urdu:** Synthetic tone par no-English-speech jawab sahi aaya; spoken transcript verify nahi hua.

**86. What is text-to-speech?**  
**English:** It reads response text aloud using a speech synthesis voice.  
**Roman Urdu:** Text-to-speech response text ko speech synthesis voice se sunata hai.

**87. Is Courtly's voice output guaranteed to sound the same on every device?**  
**English:** No. Browser voices, operating-system settings, and speakers differ.  
**Roman Urdu:** Nahi. Browser voices, operating system aur speakers mukhtalif hotay hain.

**88. How can AI playback be stopped?**  
**English:** The speech queue supports cancellation and stop controls.  
**Roman Urdu:** Speech queue mein cancellation aur stop controls maujood hain.

**89. How can the demo avoid AI audio entering the microphone recording?**  
**English:** Stop playback before capture and use the app's microphone coordination controls.  
**Roman Urdu:** Recording se pehle playback rokein aur app ke microphone coordination controls use karein.

**90. What did the 2.86-second Whisper check prove?**  
**English:** It proved the cached model loaded and rejected non-speech, not recognition accuracy.  
**Roman Urdu:** Is ne cached model ka load aur non-speech rejection dikhaya, accuracy nahi.

## MediaPipe and computer vision

**91. What is MediaPipe used for?**  
**English:** It detects face, pose, and hand landmarks from camera frames.  
**Roman Urdu:** Yeh camera frames se face, pose aur hand landmarks detect karta hai.

**92. What is a landmark?**  
**English:** It is a model-estimated point associated with a visible feature or body position.  
**Roman Urdu:** Landmark visible feature ya body position ka model-estimated point hota hai.

**93. Where does the camera analysis run?**  
**English:** The MediaPipe tasks and overlays run in the browser with local assets.  
**Roman Urdu:** MediaPipe tasks aur overlays browser mein local assets ke saath chaltay hain.

**94. Does the camera turn on automatically?**  
**English:** No. The presenter must enable it and grant browser permission.  
**Roman Urdu:** Nahi. Presenter ko camera khud on karke browser permission deni hoti hai.

**95. Is an active video stream enough to claim tracking works?**  
**English:** No. Fresh successful inference and valid landmarks are needed.  
**Roman Urdu:** Nahi. Fresh successful inference aur valid landmarks zaroori hain.

**96. How are landmarks aligned with the preview?**  
**English:** The overlay maps source-frame coordinates through the displayed video crop and canvas size.  
**Roman Urdu:** Overlay source-frame coordinates ko video crop aur canvas size ke mutabiq map karta hai.

**97. What happens when landmarks temporarily disappear?**  
**English:** The analysis marks measurements unavailable and can recover on later valid frames.  
**Roman Urdu:** Measurements unavailable dikhte hain aur baad ke valid frames par recovery ho sakti hai.

**98. Why keep presentation observations separate from legal scores?**  
**English:** Camera-derived observations are not evidence of legal reasoning or academic ability.  
**Roman Urdu:** Camera observations legal reasoning ya academic ability ka saboot nahi hoti.

**99. Does Courtly score honesty or emotion from a face?**  
**English:** No. It must not infer honesty, intelligence, emotion, or legal ability from appearance.  
**Roman Urdu:** Nahi. Chehray se honesty, intelligence, emotion ya legal ability infer nahi karni chahiye.

**100. Are camera frames stored in the performance report?**  
**English:** The component is designed to keep landmark positions out of stored aggregates.  
**Roman Urdu:** Component stored aggregates mein landmark positions nahi rakhta.

**101. What if the camera is unavailable?**  
**English:** The student can continue the hearing with camera analysis turned off.  
**Roman Urdu:** Student camera analysis band karke hearing jari rakh sakta hai.

**102. Has physical webcam inference been verified in this overnight pass?**  
**English:** No. Device use was intentionally deferred until an attended check.  
**Roman Urdu:** Nahi. Device test jaan boojh kar attended check tak roka gaya.

## Rubric, scores, charts, progression, and reports

**103. How many official advocacy criteria are there?**  
**English:** The rubric contains eight official criteria.  
**Roman Urdu:** Rubric mein aath official criteria hain.

**104. What is the weight of Radical Clarity?**  
**English:** Radical Clarity carries 15 percent.  
**Roman Urdu:** Radical Clarity ka weight 15 percent hai.

**105. What is the weight of Evidence Handling?**  
**English:** Evidence Handling carries 15 percent.  
**Roman Urdu:** Evidence Handling ka weight 15 percent hai.

**106. Who calculates the overall weighted result?**  
**English:** The backend validates criterion scores and calculates the weighted result.  
**Roman Urdu:** Backend criterion scores validate karke weighted result calculate karta hai.

**107. Why should missing criteria not become zero?**  
**English:** No observed evidence is different from a demonstrated zero-level performance.  
**Roman Urdu:** Evidence na milna, zero-level performance dikhane se alag baat hai.

**108. How does an incomplete report represent missing criteria?**  
**English:** It marks assessments unavailable and shows the coverage count.  
**Roman Urdu:** Yeh assessments unavailable dikhata aur coverage count batata hai.

**109. What is the difference between `not_observed` and `insufficient_evidence`?**  
**English:** One means no fair opportunity occurred; the other means an opportunity existed but evidence was insufficient.  
**Roman Urdu:** Pehla matlab mauqa nahi mila; doosra matlab mauqa mila magar evidence kaafi nahi tha.

**110. What does the backend do with an assessment decision?**  
**English:** It derives a consistent status and validates any score and evidence ID.  
**Roman Urdu:** Backend consistent status banata aur score aur evidence ID validate karta hai.

**111. What does the overall percentage circle communicate?**  
**English:** It displays the saved report's calculated overall percentage when available.  
**Roman Urdu:** Available honay par yeh saved report ka calculated overall percentage dikhata hai.

**112. What does the radar chart show?**  
**English:** It shows the eight criterion axes and keeps missing assessments as gaps.  
**Roman Urdu:** Yeh aath criteria ke axes dikhata aur missing assessment ko gap rakhta hai.

**113. Why are evidence quotations useful?**  
**English:** They let the student inspect which saved words support a criterion assessment.  
**Roman Urdu:** In se student dekh sakta hai ke kaun se saved alfaaz assessment ko support karte hain.

**114. What makes an improvement recommendation personalised?**  
**English:** It should connect to an observed criterion gap and the student's evidence.  
**Roman Urdu:** Recommendation observed criterion gap aur student ke evidence se juri honi chahiye.

**115. What is assessment coverage?**  
**English:** It describes how many official criteria received a valid assessment.  
**Roman Urdu:** Yeh batata hai ke kitnay official criteria ki valid assessment hui.

**116. Why are early reports provisional?**  
**English:** An early hearing may not provide enough opportunity to assess every skill.  
**Roman Urdu:** Early hearing mein har skill assess karne ka kaafi mauqa nahi mil sakta.

**117. Can a partial percentage be called a complete overall assessment?**  
**English:** No. The report must be labelled partial when criteria are missing.  
**Roman Urdu:** Nahi. Criteria missing hon to report ko partial kehna zaroori hai.

**118. What is evaluation idempotency?**  
**English:** Repeating an operation should not create duplicate persisted results.  
**Roman Urdu:** Operation dobara chalane se duplicate saved results nahi banne chahiye.

**119. What is an evaluation retry for?**  
**English:** It can try to fill unavailable assessments while preserving previously valid results.  
**Roman Urdu:** Retry unavailable assessments ki koshish karta hai aur pehle ke valid results bachata hai.

**120. What is the latest documented genuine full-hearing coverage?**  
**English:** The Phase 8C.3 Qwen 3B hearing assessed 6 of 8 criteria.  
**Roman Urdu:** Phase 8C.3 ke genuine Qwen 3B hearing mein 8 mein se 6 criteria assess huay.

**121. What are historical comparisons for?**  
**English:** They can help compare valid completed reports for the same user and relevant context.  
**Roman Urdu:** Yeh usi user ke relevant valid completed reports ka muqabla karne mein madad de sakte hain.

**122. How can a report be saved or printed?**  
**English:** The report view supports browser print or Save as PDF.  
**Roman Urdu:** Report view se browser print ya Save as PDF use kiya ja sakta hai.

## Testing, privacy, limitations, and future work

**123. How many backend tests passed in the final run?**  
**English:** The final full backend suite passed 648 tests, with one skipped.  
**Roman Urdu:** Final full backend suite mein 648 tests pass aur aik skip hua.

**124. How many frontend tests passed?**  
**English:** The complete Node regression suite passed 107 tests.  
**Roman Urdu:** Mukammal Node regression suite ke 107 tests pass huay.

**125. Why run TypeScript checks?**  
**English:** TypeScript checks catch type errors before the browser runs the application.  
**Roman Urdu:** TypeScript check browser chalne se pehle type errors pakarta hai.

**126. Why run Ruff?**  
**English:** Ruff checks Python code for common defects and style problems.  
**Roman Urdu:** Ruff Python code mein aam defects aur style problems check karta hai.

**127. What did SQLite integrity checks verify?**  
**English:** They confirmed database structure integrity and found no foreign-key violations.  
**Roman Urdu:** In checks ne database integrity confirm ki aur foreign-key violation nahi mila.

**128. Why use disposable databases for runtime tests?**  
**English:** They let tests exercise writes without changing real student records.  
**Roman Urdu:** Disposable databases par tests writes kar sakte hain baghair real student records badlay.

**129. What protects against duplicate transcript turns?**  
**English:** Stable turn identifiers and backend persistence checks prevent duplicate saved entries.  
**Roman Urdu:** Stable turn IDs aur backend checks duplicate saved entries rokte hain.

**130. Why back up the database before migration checks?**  
**English:** A verified backup protects existing records if an additive schema change goes wrong.  
**Roman Urdu:** Verified backup additive schema change mein masla ho to existing records bachata hai.

**131. What is the privacy principle for camera checks?**  
**English:** Ask permission first, process locally, and do not treat appearance as legal evidence.  
**Roman Urdu:** Pehle permission lein, locally process karein, aur appearance ko legal evidence na samjhein.

**132. Why was no real microphone or webcam used overnight?**  
**English:** The user was asleep, so unattended physical recording was prohibited.  
**Roman Urdu:** User so raha tha, is liye bina nigrani physical recording mana thi.

**133. What does a passing automated test not prove?**  
**English:** It does not prove real browser, device, inference, or speaker behaviour.  
**Roman Urdu:** Is se real browser, device, inference ya speaker behaviour sabit nahi hota.

**134. Why was the first pytest run not accepted as the final result?**  
**English:** Its temporary base path was invalid; the corrected full rerun passed.  
**Roman Urdu:** Us ka temporary path ghalat tha; durust path ke saath full rerun pass hua.

**135. Why did ESLint first report generated bundle errors?**  
**English:** The dedicated Next build folder was missing from ESLint's generated-output ignore list.  
**Roman Urdu:** Dedicated Next build folder ESLint ke generated-output ignore list mein nahi tha.

**136. What is the main evaluator limitation?**  
**English:** Qwen 3B does not reliably assess all eight criteria on every run.  
**Roman Urdu:** Qwen 3B har run mein aath criteria reliably assess nahi karta.

**137. What is the main RAG limitation?**  
**English:** The current corpus does not establish verified Pakistani primary-law coverage.  
**Roman Urdu:** Current corpus verified Pakistani primary-law coverage sabit nahi karta.

**138. What browser verification remains?**  
**English:** A live attended browser console, network, and interaction review remains pending.  
**Roman Urdu:** Live browser console, network aur interaction review abhi pending hai.

**139. What device verification remains?**  
**English:** Real microphone transcription, audible TTS, camera operation, and landmark overlays need an attended check.  
**Roman Urdu:** Real mic transcription, audible TTS, camera aur landmark overlay ka attended check baqi hai.

**140. What is a sensible future evaluator improvement?**  
**English:** Benchmark a better-resourced evaluator on frozen transcripts and human-reviewed evidence before deployment.  
**Roman Urdu:** Deployment se pehle behtar resources wale evaluator ko fixed transcripts aur human-reviewed evidence par benchmark karein.

**141. What is a sensible future RAG improvement?**  
**English:** Add provenance- and rights-verified sources only after legal and academic review.  
**Roman Urdu:** Sirf legal aur academic review ke baad provenance aur rights-verified sources add karein.

**142. What is a sensible future accessibility improvement?**  
**English:** Test keyboard navigation, captions, contrast, and screen-reader flows with users.  
**Roman Urdu:** Users ke saath keyboard, captions, contrast aur screen-reader flows test karein.

**143. What should happen if Ollama is unavailable during the demo?**  
**English:** Use the typed interface and short fallback; do not claim live AI responses.  
**Roman Urdu:** Typed interface aur short fallback use karein; live AI response ka dawa na karein.

**144. What should happen if the microphone fails?**  
**English:** Continue with typed submissions and explain the device limitation.  
**Roman Urdu:** Typed submissions se kaam jari rakhein aur device limitation batayein.

**145. What should happen if the camera fails?**  
**English:** Continue without camera analysis; the hearing does not require it.  
**Roman Urdu:** Camera analysis ke baghair hearing jari rakhein; yeh lazmi nahi.

**146. What is the honest final project claim?**  
**English:** Core software and regressions pass, but evaluator and device verification remain limited.  
**Roman Urdu:** Core software aur regressions pass hain, magar evaluator aur device verification mehdood hai.

