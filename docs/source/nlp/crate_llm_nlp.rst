..  crate_anon/docs/source/nlp/crate_python_regex.rst

..  Copyright (C) 2015, University of Cambridge, Department of Psychiatry.
    Created by Rudolf Cardinal (rnc1001@cam.ac.uk).
    .
    This file is part of CRATE.
    .
    CRATE is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.
    .
    CRATE is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
    GNU General Public License for more details.
    .
    You should have received a copy of the GNU General Public License
    along with CRATE. If not, see <https://www.gnu.org/licenses/>.

.. _llm_nlp:

CRATE's LLM regex NLP
===============================================================================

**In development.**

TO DO
-------------------------------------------------------------------------------

- **MB review** of design.

- **Version control.** Is a user-specified classifier (question) name, which
  can incorporate a version, sufficient for version control, including
  labelling it in the output? This might be the simplest option. Otherwise we
  would be trying to store something of the model, filters, instructions, and
  criteria.

- **Database output.** Core connection to CRATE NLP systems and the database
  interface, particularly for the outputs.

  Possible structures:

  - Tables by classifier, according to the type/options available, e.g.

    .. code-block:

        hopelessness
            noul
        mood_classifier
            choice, confidence, p_euthymic, p_elated, p_depressed, ...
        python_skill
            score, legend_0, legend_1, ..., confidence, p_0, p_1, ...

    REASONABLE OR BEST? At least good from the researcher perspective. But
    fiddly column name management.

  - tables by classifier, with predefined structure according to type, e.g.

    .. code-block:

        hopelessness
            version, noul
        mood_classifier
            version, choice, confidence, probabilities
        python_skill
            version, score, legend, confidence, probabilities

    GOOD OR BEST? Has core values for researchers (noul, choice/confidence,
    score/confidence) but keeps a constant table structure.

  - blended by classifier, separated by type, e.g.

    .. code-block:

        nlp_output_noul
            classifier_name, version, noul
        nlp_output_choice
            classifier_name, version, choice, confidence, probabilities
        nlp_output_score
            classifier_name, version, score, legend, confidence, probabilities

    Likely BAD for researchers.

  - tables by classifier, otherwise common structure, e.g.

    .. code-block:

        hopelessness
            version, model_results_mush
        mood_classifier
            version, model_results_mush
        python_skill
            version, model_results_mush

    Definitely BAD for researchers.

  - or even

    .. code-block:

        nlp_output
            classifier_name, version, model_results_mush

    Definitely BAD for researchers.

- **Thought around multiple hits per document.** Since the whole document goes
  into the LLM, we probably just have to consider these per-document decisions.

- **Interface for researcher development.**

  It should be easy for researchers to take a bunch of specimen input documents
  and run a set of questions over them, producing output for inspection. This
  should be fine for CPU use, although if a suitable GPU is available, great.

  Is there a **length check** problem? I once saw this, with CPU-based
  GEV-26B-Decide: *"[transformers] Token indices sequence length is longer than
  the specified maximum sequence length for this model (698 > 512). Running
  this sequence through the model will result in indexing errors"*. And when
  that happened, performance dropped to garbage.

- **Output validation by researchers.**

  Helpfully, no separate validation mode is required. For CRATE's Python regex
  NLP, we have two stages: (a) does the basic keyword regex hit, and (b) does
  the full structured regex hit? However, here we are operating differently.
  Every result will have a basic regex hit, and every one will produce
  classifier output (which may be negative or positive, but now on a continuous
  confidence/probability scale that the user can worry about later).

  For a binary model, researchers will take the output probability, and one
  standard (and easy-to-calculate) metric will be the area under the receiver
  operating characteristic curve, AUROC_ (sometimes called AUC, or ROC AUC).
  The principle is that this value quantifies the overall performance of a
  decision model (0.5 random performance, 1.0 perfect performance -- if less
  than 0.5, it is classifying above chance but backwards). The actual threshold
  for a given classification use depends on the desired balance of sensitivity
  and specificity.

- Consideration around parallelisation, particularly in a multi-GPU
  environment. Is this most straightforward as "one GPU per process"?

Overview
-------------------------------------------------------------------------------

CRATE supports natural language processing (NLP) via large language models
(LLMs). Specifically, CRATE supports "decision model". A decision model is an
LLM_ customised to make specific decisions and return a specific output format.
They are typically more efficient, and provide usefully constrained output,
compared to more conventional "generative models" (which produces text that
may embody a decision if so instructed).

From a researcher's point of view, the process of creating NLP tools works like
this:

- Questions can be:

  - **Binary** (yes/no) ("noul"), e.g. "Does this text show tardive
    dyskinesia?".
    
    The model will provide a probability of the "yes" answer.

  - **Categorical** ("choice"), e.g. "Is the patient's mood euthymic,
    depressed, elevated, other, or not specified?"
    
    The model will provide a probability for each category (these probabilities
    summing to 1). It will also provide a quantity called "confidence" (see
    https://docs.typesafe.ai/confidence), which is (p_max - (1 / n)) / (1 - (1
    / n)), where p_max is the maximum probability and n is the number of
    options. Confidence is 1 when only one option has probability 1, and 0 when
    all options have equal probability.

  - **Scored** ("score"), e.g. "Rate the severity of this patient's anxiety on
    a scale of 1 to 5," where you have defined scale meanings.

    This will produce a probability for each scored option, a confidence, and
    a weighted score representing an "overall" decision.

- You write your instructions to the LLM in a configuration file. This may
  include examples of text, but those should be examples that you invent
  yourself (e.g. based on clinical experience); as a result, the configuration
  file is both self-contained and publishable, containing no data relating to
  real patients.

- As part of this, you also pick an actual pre-trained LLM. This is a trade-off
  of language performance, speed, and your size. You can test LLMs on a
  computer with only a CPU_ (or several), but real-world use of LLMs requires a
  GPU_ (or several) with sufficient VRAM_ to hold the model. (GPUs typically
  provide a speedup of 10- to 100-fold over CPUs.)

- It is extremely inefficient to pass very large quantities of text through
  LLMs, where they may be irrelevant. Therefore, CRATE supports pre-filtering;
  you define text terms that are required (or, must be absent) for a given
  piece of text to get passed to the LLM.

Choosing a model
-------------------------------------------------------------------------------

While it is in theory possible to train your own LLM (a "foundation_" model),
that is wildly impractical for most users. It is also possible to take a
pre-trained LLM and train it further on local data. However, the premise of the
models here is that they are fully pre-trained, except for the dynamic setup
that you do by feeding it the right set of prompts -- and feeding in the
correct prompts (instructions) is all the customisation that you need to
perform well, if the LLM is sophisticated enough. So the objective here is to
choose a pre-trained model that is good enough for your purposes.

Models have various internal architectures. Some technical background is at
https://docs.typesafe.ai/concepts/system-one. The terms "System 1" and "System
2", when used in this context, refer to Kahneman_'s fast-automatic and
slow-deliberative modes of thought, respectively, roughly equivalent to
"unconscious parallel" and "conscious serial" models of human decision-making.
Broadly, good models "think" fast via System 1 methods, and then if they are
unsure, apply second-stage System 2 "thinking" to make the final decision.

The prototypical decision model was Jev_, released in Sep 2026. As of Dec 2026,
one good candidate is ``autotrust/GEV-26B-Decide`` (released Oct 2026), whose
description in the Hugging Face database is
https://huggingface.co/autotrust/GEV-26B-Decide. It implements "adaptive
thinking", i.e. System 1 always, then System 2 if the leading probability is
below a threshold.

The "B" in a model's name indicates the number of parameters, in billions;
for example, GEV-26B-Decide has 26 billion parameters.

For a model to work with CRATE, it needs to be compatible with the
DecisionPipeline_ in Transformers_. This pipeline also produces constant output
for constant input, unlike the typical mode of use for generative LLMs (which
incorporate randomness via "temperature" and can give different answers at
different times).

Some models have versions that are cut down, either by using fewer parameters,
or by using less accurate arithmetic (e.g. 4-bit floating point values).

Defining questions via configuration files
-------------------------------------------------------------------------------

CRATE uses "questions" defined in TOML_ files.

Each question is a top-level section in the TOML file. You can have more than
one question in a file, grouping them as you choose, or you can keep them
separate, as you prefer. If you are publishing your instructions for
reproducibility, a single file for your question(s) may be a useful unit of
publication.

Examples
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

We will illustrate the options using a few fictional questions, then describe
the options.

.. code-block:: toml

    # -----------------------------------------------------------------------------
    # NOUL (BINARY): A symptom detector.
    # -----------------------------------------------------------------------------
    # This is an exceptionally basic skeleton of a "noul" (binary) task.
    # It is not a real-world example.

    [hopelessness_v1]

    type = "noul"
    instructions = "Is hopelessness reported?"

    # -------------------------------------------------------------------------
    # CHOICE (CATEGORICAL): A mood classifier.
    # -------------------------------------------------------------------------
    # This is an exceptionally basic skeleton of a "choice" (categorical) task.
    # It is not a real-world example.

    [mood_classifier_v1]

    type = "choice"
    instructions = "What mood state is described?"

    [mood_classifier_v1.criteria]

    euthymic = "A normal mood state is reported."
    elated = "Elation, hypomania, or mania is reported."
    depressed = "Low mood or depression is reported."
    unknown = "Mood state is not described."
    other = "Another mood state is reported."

    # -------------------------------------------------------------------------
    # SCORE (SCORED): A rating scale.
    # -------------------------------------------------------------------------
    # This is obviously a silly and contrived example.

    [python_skill_v1]

    type = "score"
    instructions = "How much Python experience does the candidate have?"
    criteria = [
        "Little or no experience in Python.",
        "Regular use for simple projects.",
        "Experienced Python developer.",
    ]

    # -------------------------------------------------------------------------
    # BINARY (NOUL): A more realistic example.
    # -------------------------------------------------------------------------

    [tardive_dyskinesia_v2]

    model = "autotrust/GEV-26B-Decide"
    type = "noul"
    instructions = """
    # Tardive dyskinesia classifier

    ## Question

    Does the patient have, or has the patient ever had, tardive dyskinesia?

    ## Context

    The document to be classified is a de-identified piece of text from a note
    or letter, taken from an electronic health record system of a UK National
    Health Service Trust. Most such documents are written by clinicians working
    for that Trust. A few may be written by external professionals, such as
    health professionals referring into the Trust, and a very few may be
    written by patients or carers.

    ## De-identification process

    - Patient identifying details should have been replaced with "[XXX]" or
      "[__PPP__]".

    - Identifying details of third parties (such as family members) are
      typically replaced with "[QQQ]" or "[YYY]" or "[__TTT__]".

    - References to information that might identify someone generically are
      typically replaced with "[ZZZ]" or "[~~~]", but those markers do not
      necessarily distinguish the patient clearly from other people (e.g.
      institutional postcodes or telephone numbers also might be replaced with
      these markers).

    ## References to the clinician

    If not otherwise specified, any first-person pronoun references (e.g.
    "I think...") probably refer to a clinician.

    ## References to the patient

    The patient may be referred to via a de-identification marker, or
    generically as the "patient", "patient", "service user", or "pt"
    (particularly in short-form notes).

    If a person is being referred in the third person ("he says...", "she tells
    me..."), with no explicit indication as to who they are, then that
    third-person reference is usually to the patient. If the patient
    identifies as non-binary, or the clinician is unsure, the singular patient
    may be referred to via a third-person plural pronoun (e.g. "they
    report..."). Sometimes other non-binary neo-pronouns may be used.

    ## References to other people

    Sometimes, third-party references may be to a family member, a carer, a
    friend, another member of staff, etc.

    ## Tardive dyskinesia

    Tardive dyskinesia is a movement disorder typically caused by long-term
    exposure to antipsychotic medications, particularly first-generation or
    "typical" antipsychotics. Most commonly, it appears as abnormal writhing
    movements of the face or tongue (orofacial movements). If abbreviated, it
    is normally abbreviated to "TD".

    Tardive dyskinesia might be referred to explicitly, or its symptoms might
    be described without it being named.

    ## Permitted information

    Use only the information in the text provided. Do not assume the presence
    of tardive dyskinesia based on psychiatric diagnosis, or medication
    exposure, or any other information; use only explicit mentions.

    ## Threshold

    Include suspected as well as confirmed tardive dyskinesia.
    """

    [tardive_dyskinesia_v2.criteria]

    true = """
    Tardive dyskinesia is reported or affirmed, or described as being
    suspected; or a movement disorder of the tongue or face is reported without
    a clear diagnosis.

    Examples:
    - Patient has tardive dyskinesia.
    - Orofacial dyskinesia noted.
    - [XXX] has had TD for 5 years.
    - Abnormal tongue movements noted.
    - On examination, writhing facial movements observed.
    - O/e tardive dyskinesia.
    - Patient has been diagnosed with tardive dyskinesia.
    - Abnormal orofacial movements; I suspect she has TD.
    - As well as parkinsonism, he has signs of early tardive dyskinesia.
    """

    false = """
    There is no explicit mention of tardive dyskinesia, and no mention of
    tongue or face movements without providing a diagnosis that is not tardive
    dyskinesia; or tardive dyskinesia is explicitly negated; or relevant
    abnormal movements are negated; or TD is mentioned as a potential future
    risk; or TD is mentioned about another person.

    Examples:
    - No signs of tardive dyskinesia.
    - O/e no dyskinesia.
    - Risk of tardive dyskinesia with long-term use discussed.
    - Has never had symptoms of tardive dyskinesia.
    - No abnormal movements noted.
    - Patient has been on antipsychotics for years, but no TD reported.
    - His friend developed TD and he is worried about this possibility.
    - This is not TD, but he has akathisia.
    """

    [tardive_dyskinesia_v2.filters.include]

    regex = [
        '\b anti-?psychotic',
        '\b bradykine[sia|tic]',
        '\b dyskine[sia|tic]',
        '\b fac[e|ial]',
        '\b involuntary',
        '\b tardive',
        '\b movement',
        '\b parkinson',
        '\b rigid',
        '\b tremor',
        '\b writh[e|ing]',
    ]

Note that you can finish lines with ``\`` to remove newlines from the output,
and LLMs do not ignore whitespace entirely, but this seems unnecessary and it's
easier to write paragraphs without worrying about this.

Options
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

- ``model``

  Specify the tag for the pre-trained LLM that you want to use. It is highly
  recommended that you do so, for consistency. You would only not specify it if
  you want to test the same question on a range of LLMs, before picking one.

- ``type``

  The LLM needs this. One of: ``noul``, ``choice``, ``score``.

- ``instructions``

  The LLM needs this. Text (or a dictionary object) expressing your question.

  Within LLM prompts, Markdown_ is a traditional and simple formatting language
  for expressing structure like headings (as shown in the extended example
  above).

- ``criteria``

  Optional, but most questions are improved by specifying criteria explicitly
  for different options, as shown above.

  For binary tasks, specify criteria named ``true`` and ``false``. For
  classification tasks, specify criteria for each option. For scoring tasks,
  specify the criteria as an ordered list of options; these will be mapped to
  the scores 0, 1, 2, etc.

- ``filters.include`` and ``filters.exclude``

  Optional filters to apply to the text, to decide whether it should be sent to
  the LLM for this question. If no filters are specified, the text will be sent
  to the LLM. If you specify ``filters.include``, only text that matches these
  filters will be used. If you specify ``filters.exclude`` (which is much less
  common and possibly not sensible), only text that does NOT pass these filters
  will be used.

  Each filter section can take one or more of the following ways of specifying
  text patterns (and for each way, you can specify a single string or a list
  of strings).

  - ``literal``

    A literal pattern to match, anywhere in the source document. For example,
    "here" would match "here", "hereafter", "The stratosphere contains very
    little water vapour".

  - ``literal_at_word_boundaries``

    A literal pattern to match, anywhere in the source document, but it must
    start and end at a word boundary. For example, "here" would match "here" or
    "Please come here, Dr Stephens."

  - ``sql_like``

    A pattern that mimics what you'd use in a standard SQL_ query such as
    ``SELECT textfield FROM sometable WHERE textfield LIKE '%mood%'``.
    Like SQL, it is applied to the whole text -- so "mood" will match only
    a text field that is exactly "mood", and you probably want "%mood%" in this
    circumstance. It supports this syntax (which is broadly ANSI SQL-92 plus
    T-SQL_):
    
    - ``%`` match any sequence of characters (including newlines)
    - ``_`` match any single characters (including newlines)
    - ``[...]`` matches a single character in a list or range (e.g. ``[a-f]``,
      ``[0-9]``).
    - ``[^...]`` matches a single character NOT in the list or range.
    - ``[%]``, ``[_]``, ``[[]'`, ``[]]`` escape wildcards as literals.

  - ``regex``

    A string used as a Python regular expression (regex), to be matched
    anywhere in the input text (via the ``search()`` method).

    Beware: if you use regular expressions, make sure to use single quotes
    (TOML literal strings) to cope with regex escape characters like backslashes.

  If you specify more than one pattern in a filter section, the whole filter
  behaves as if they are all joined with logical OR (i.e. a filter with
  elements A, B, C will match if the input text matches A or B or C).

Writing prompts ("prompt engineering")
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Prompt engineering is the engineering of prompts, not engineering done quickly.
It is an art, but one that is readily learned. The best way is to look at
examples. A core principle is to make all your assumptions spoken.

It is perfectly possible to draft a prompt using a public LLM, like Google's or
ChatGPT_. But be sure you do not use any patient data!

Examples of the use of Jev_ in medicine and beyond include:

- TypeSafe (2026), "TypeSafe Jev Tutorial: From First Call to Production",
  https://www.jev-tutorial.org/tutorials.
- Madrid-Garcia & Merino-Barbancho (2026), "Jev in Medicine: A Benchmark
  Evaluation"; https://arxiv.org/html/2609.34024v3.
- Briton (2026), "Testing Jev on MentalBench",
  https://localscribe.co/posts/testing-jev-on-mentalbench/.
- Platformization (2026), "101 Real-World Examples of How to Use Jev",
  https://hackernoon.com/101-real-world-examples-of-how-to-use-jev.

Hints and warnings
-------------------------------------------------------------------------------

- **Tokenizer length limits.** If this message appears:

  .. code-block:: none

    [transformers] Token indices sequence length is longer than the specified
    maximum sequence length for this model (698 > 512). Running this sequence
    through the model will result in indexing errors

  then the inputs to the model are too long for the tokenizer in use. This may
  reduce the model's performance to garbage. Try an alternative tokenizer
  approach.

  (A tokenizer_ is a component that converts text to numbers. Models use
  numbers.)

- **Monitoring VRAM.** On NVidia GPU devices, use the ``nvidia-smi`` tool.




.. _AUROC: https://en.wikipedia.org/wiki/Receiver_operating_characteristic
.. _ChatGPT: https://chatgpt.com/
.. _CPU: https://en.wikipedia.org/wiki/Central_processing_unit
.. _DecisionPipeline: https://huggingface.co/blog/decision
.. _foundation: https://en.wikipedia.org/wiki/Foundation_model
.. _GPU: https://en.wikipedia.org/wiki/Graphics_processing_unit
.. _Jev: https://en.wikipedia.org/wiki/Jev_(AI_model)
.. _Kahneman: https://en.wikipedia.org/wiki/Thinking,_Fast_and_Slow
.. _LLM: https://en.wikipedia.org/wiki/Large_language_model
.. _Markdown: https://en.wikipedia.org/wiki/Markdown
.. _NLP: https://en.wikipedia.org/wiki/Natural_language_processing
.. _SQL: https://en.wikipedia.org/wiki/SQL
.. _tokenizer: https://en.wikipedia.org/wiki/Large_language_model#Tokenization
.. _TOML: https://toml.io/en/
.. _Transformers: https://huggingface.co/docs/transformers/en/index
.. _T-SQL: https://en.wikipedia.org/wiki/Transact-SQL
.. _VRAM: https://en.wikipedia.org/wiki/Video_random-access_memory
