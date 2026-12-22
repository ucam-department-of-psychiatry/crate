..  crate_anon/docs/source/website_using/nlp_classification.rst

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

NLP Classification interface
----------------------------

Introduction
~~~~~~~~~~~~

CRATE provides a user interface for human validation of NLP results.

Using a series of form wizards, an administrator (superuser) can create samples
of anonymised free text and any associated NLP results. The administrator
assigns the samples to other users for validation, along with a question
and possible answers.

The users performing the validation see each free text record from the sample in
turn, with any NLP matches highlighted. Answering the question advances to the
next record.

The administrator can then export all of the recorded answers for analysis and
e.g. precision and recall calculations.


Example
~~~~~~~

Here is an example to describe how the system works:

Suppose you wish to validate the results of the C-reactive protein (CRP) NLP
tool. As an administrator, you log in to CRATE and select **Administration**,
under **NLP Classification** from the home page. From here, simply work down the
list of form wizards under **Quick setup**:

**Tasks and questions**

Here, you create an abstract concept of a task, with one or more questions. It
is abstract in the sense that it is not associated with specific data yet.

*Select an existing task, or create a new one*
    
    Choose a task to edit, or choose the option to create a new task.

*Task details*
    
    The Task is the central concept, e.g. ``Assessing CRP accuracy for Bob's
    study``. Provide a name.

*Question title*

    The Question is presented to the user classifying the NLP records. In our
    example this could be: ``Does this text show a C-reactive protein (CRP)
    value AND that value matches the NLP output?``. There can be more than one
    question per task. ***

*Select options*

    Choose the available answers for the question. At first, this list may be
    blank; if so, move to the next step (Create Options) and the options you
    enter will be auto-selected.
    
    A yes/no choice (or other binary pair) makes it easier to calculate
    precision and recall. CRATE support more than two choices, though, and you
    can re-run the form wizard to add more options.

*Create options*
    You can add new options here. The form allows you to add two at a time, but
    you can always re-edit the task and add more.

**Sample data**

Here, you associate a task with a sample of data. You define a source table
(where your text came from -- e.g. ``progress_notes``) and a CRATE NLP output
table (where the corresponding NLP results are stored, e.g. ``crp``).

*Source table definition*

    This describes the table from where the anonymised records are to be
    sampled, e.g. column ``text`` of ``clinical_documents``. You will also need
    to provide a primary key or other unique column for this table.

    You can re-use existing source table definitions, but the first time you
    will need to create a new source table definition.

    The next three steps are part of the source table definition: table name,
    primary key (or other unique column), and text column. These steps will be
    skipped if you select a table definition that already exists.

*Source table name*

    In the second step, you pick a table from the source database, such as a
    table containing your de-identified source text (which you ran an NLP tool
    over).

*Source table's primary key or other unique column*

    Choose a unique column (such as a primary key) for the source table you
    are working with.

*Source text column*

    Choose the column containing the text that needs review.

*NLP table definition*

    Create or edit an NLP table definition. The next three steps are part of
    this definition (table name, primary key or other unique column, and
    additional NLP results columns to display alongside the text). These steps
    will be skipped if you select a table definition that already exists.

*NLP table name*

    This describes the table from where the associated NLP records are to be
    fetched, e.g. ``crp``.
    
*NLP table's primary key or other unique column*
    
    You will also need to provide a primary key or other
    unique column for this table, e.g. ``_pk``.

*Additional columns to display from NLP table*
    
    Optionally you can select any additional columns from this table to be
    displayed to the user alongside the anonymised text, which would assist the
    user in validating the NLP. In our example these could be ``relation``,
    ``tense``, ``units``, ``value_mg_L``, ``value_text``, ``variable_name`` and
    ``variable_text``.

*Sample size*

    You need to enter the number of records for the user to classify (e.g. 200).

*Search term*

    Here you specify text on which to pre-filter the source records, e.g.
    ``CRP``.

Once you complete this last step, a sample is created. This is done as a
back-end task, as it may take a few moments.

**User assignments**

In this section, you can create an assignment for a user, by specifying:

*Task*

    A task that you set up.

*Question*

    A specific question from that task. (**TO DO: Considering strategy.**)

*Sample*

    A sample of source records (with their associated NLP results) that you
    defined.

*User*

    A CRATE user to do the work.

The user(s) performing the classification then log into CRATE themselves
and select **User classification**, under **NLP Classification** from the home
page. From here, they can see their assignments in a table. If there are any
records not yet classified, they should be accessible from the link under
**Status**.

Each record is then presented to the user in turn, along with the question and
available answers to the question.

Once classification is complete, the administrator can view and export the
results in a number of formats from the **NLP Classification** home page, via
the link **Export answers**.


Internal representations
~~~~~~~~~~~~~~~~~~~~~~~~

Internally, the system represents the following concepts:

- ``Task`` (table ``nlp_classification_task``): as above; represents the
  classification task, and is the root concept.

- ``Option`` (table ``nlp_classification_option``): as above; represents one of
  several possible options that the user may choose from, when answering the
  question for a specific task. Not itself associated with any specific task or
  other concept.

- ``Question`` (table ``nlp_classification_question``): as above; represents
  the question that a user is asked. Associated with a single ``Task`` (but
  several questions may be associated with a single ``Task``), and with several
  ``Option`` records.

- ``TableDefinition` (table ``nlp_classification_tabledefinition``): represents
  a table in a database visible to CRATE (e.g. source database, or NLP results
  database), with the name of its single primary key column.

- ``Column`` (table ``nlp_classification_column``): represents a column in a
  database (e.g. source database, or NLP results database), with the column
  name; associated with a single ``TableDefinition``.

- ``Sample`` (table ``nlp_classification_sample``): an abstract representation
  of a sample of records. Represents a source database column (see ``Column``); 
  an NLP results table (see ``TableDefinition``); a textual search term;
  an integer sample size; and a seed used by a random number generator, to
  generate pseudo-random but reproducible samples.

- ``SourceRecord`` (table ``nlp_classification_sourcerecord``): represents an
  individual source record (+/- one NLP result). Represents the corresponding
  ``Sample``, the source record's primary key value; the corresponding NLP
  record's PK value; and an integer random-ordering value (within all source
  record/NLP record combinations considered). One ``SourceRecord`` is created
  for every possible source record (+/- NLP) combination, and later on the
  actual sub-sample is created (via the creation of the correct number of
  ``UserAnswer`` objects). One source record may have multiple NLP results, in
  which case multiple ``SourceRecord`` objects are created for it.

- ``Assignment`` (table ``nlp_classification_assignment``): maps a User to the
  combination of a ``Task``, a ``Sample``, and a ``Question``. Creation of the
  assignment in turn creates multiple ``UserAnswer`` records, which
  instantiates the actual sample, via the ``random_order`` property of the
  ``SourceRecord`` objects.

- ``UserAnswer`` (table ``nlp_classification_useranswer``): encodes a user's
  answer. Links an ``Assignment``, a ``SourceRecord``, and the user's decision
  (an ``Option``).
