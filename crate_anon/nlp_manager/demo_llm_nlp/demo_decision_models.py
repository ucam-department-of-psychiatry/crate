r"""
crate_anon/nlp_manager/demo_llm_nlp/demo_decision_models.py

===============================================================================

    Copyright (C) 2015, University of Cambridge, Department of Psychiatry.
    Created by Rudolf Cardinal (rnc1001@cam.ac.uk).

    This file is part of CRATE.

    CRATE is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    CRATE is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with CRATE. If not, see <https://www.gnu.org/licenses/>.

===============================================================================

**Demonstrate large language model (LLM) decision models for NLP.**

"""

# =============================================================================
# Imports
# =============================================================================

import argparse
import json
import logging
import os
from typing import Any, Generator, Optional, TextIO

# import accelerate
from cardinal_pythonlib.datetimefunc import get_now_utc_pendulum
import regex
import tomli
from transformers import AutoTokenizer, DecisionPipeline, pipeline

from crate_anon.common.regex_helpers import (
    at_wb_start_end,
    escape_literal_string_for_regex,
    regex_or,
)
from crate_anon.nlp_manager.regex_func import compile_regex

log = logging.getLogger(__name__)


# =============================================================================
# Constants
# =============================================================================

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.abspath(os.path.join(THIS_DIR, os.pardir))
Q_DIR = os.path.join(BASE_DIR, "questions")
INPUT_DIR = os.path.join(BASE_DIR, "input")

JSON_INDENT = 4
DATEFORMAT_NOTZ_PRECISE = "%Y-%m-%dT%H:%M:%S.%f"
# e.g. 2013-07-24T20:04:07.123456


class QuestionKeys:
    """
    Keys used in TOML files to define questions, within a section defining
    a question by its name.
    """

    # Filtering:
    FILTERS = "filters"
    # Model choice:
    MODEL = "model"
    TOKENIZER = "tokenizer"
    # Actual LLM instructions:
    TYPE = "type"
    INSTRUCTIONS = "instructions"
    CRITERIA = "criteria"

    # Filter INTERNAL keys only (not used in config file):
    _FILTER_INCLUDE_REGEX = "_filter_include_regex"
    _FILTER_INCLUDE_COMPILED_REGEX = "_filter_include_compiled_regex"
    _FILTER_EXCLUDE_REGEX = "_filter_exclude_regex"
    _FILTER_EXCLUDE_COMPILED_REGEX = "_filter_exclude_compiled_regex"


class FilterTypeKeys:
    """
    TOML keys for question filters, found within a question's section.
    """

    INCLUDE = "include"
    EXCLUDE = "exclude"


class FilterValueKeys:
    """
    TOML keys within a filter include/exclude section.
    """

    KEYWORD_LITERAL = "literal"
    # ... one or more string literals, anywhere
    KEYWORD_LITERAL_AT_WORD_BOUNDARIES = "literal_at_word_boundaries"
    # ... one or more string literals, at word boundaries, anywhere
    SQL_LIKE = "sql_like"
    # ... an SQL LIKE clause; needs leading/trailing '%' to match anywhere
    REGEX = "regex"
    # ... one or more Python regexes to apply via search()
    # ... For which TOML *literal* strings, with single quotes, are typically
    #     required to support the necessary escape characters.

    # All regular expressions are case-insensitive, use verbose mode
    # (permitting)
    # - All regular expressions are case-insensitive.


class ResultKeys:
    """
    Dictionary keys used in a per-document results section.
    """

    METADATA = "metadata"
    RESULTS = "results"


class MetadataKeys:
    """
    Dictionary keys used within the "metadata" section of per-document results.
    """

    INPUT_FILENAME = "input_filename"
    TOKENIZER = "tokenizer"
    LLM_NAME = "llm_name"
    LLM_START_TIME_UTC = "llm_start_time_utc"
    LLM_TIME_TAKEN_S = "llm_time_taken_s"
    QUESTION_FILTERS = "question_filters"


class MetadataQuestionKeys:
    """
    Dictionary keys used within the "metadata.question_filters" section of
    per-document results.
    """

    HAS_FILTER = "has_filter"
    FILTER_INCLUDE_REGEX = "filter_include_regex"
    FILTER_EXCLUDE_REGEX = "filter_exclude_regex"
    PASSED_FILTER = "passed_filter"
    FILTER_START_POS_ONE_BASED = "filter_start_pos_one_based"


# =============================================================================
# TOML support functions
# =============================================================================


def read_toml_config(file_path: str) -> dict[str, Any]:
    """
    Read and parse a TOML configuration file using tomli.

    Args:
        file_path (str): Path to the TOML file

    Returns:
        dict[str, Any]: Parsed configuration as dictionary

    Raises:
        FileNotFoundError: If the file doesn't exist
        tomli.TOMLDecodeError: If the file contains invalid TOML
    """
    try:
        with open(file_path, "rb") as file:
            config = tomli.load(file)
        return config
    except FileNotFoundError as e:
        raise FileNotFoundError(
            f"Configuration file not found: {file_path}"
        ) from e
    except tomli.TOMLDecodeError as e:
        raise tomli.TOMLDecodeError(
            f"Invalid TOML in file {file_path}: {str(e)}"
        ) from e


def read_strlist(d: dict[str, Any], key: str) -> list[str]:
    """
    Reads d[key], which can be a string or list of strings, and returns a list
    of strings. Raises ValueError if something is amiss.
    """
    v = d.get(key, [])
    if isinstance(v, str):
        return [v]
    if not isinstance(v, list) or not all(isinstance(item, str) for item in v):
        raise ValueError(f"Expected {key} to be a string or list of strings")
    return v


# =============================================================================
# Regex support
# =============================================================================


def literal_to_regex(x: str) -> str:
    """
    Input: a simple piece of text to find via regex search().
    Output: a regex, as text.
    """
    return escape_literal_string_for_regex(x)


def literal_at_word_boundaries_to_regex(x: str) -> str:
    """
    Input: a simple piece of text to find at a word boundary.
    Output: a regex, as text.
    """
    return at_wb_start_end(literal_to_regex(x))


def sql_like_to_regex(pattern: str) -> str:
    """
    Input: piece of text to find in ANSI SQL-92 'LIKE' syntax.
    Output: a regex.

    This function drafted with Google AI mode and checked/modified.

    Syntax supported:
    - That for "... WHERE match_expression LIKE pattern".
    - '%' matches zero or more arbitrary characters (including newlines)
      (ANSI-92 syntax).
    - '_' matches any single arbitrary character (including newlines)
      (ANSI-92 syntax).
    - [a-z], [abc], [^a-z] patterns (T-SQL syntax):

      - '[...]' matches a single character in a list or range (e.g., [a-f],
        [0-9]).
      - '[^...]' matches a single character NOT in the list or range.
      - '[%]', '[_]', '[[]', '[]]' escape wildcards as literals.

    - Unclosed '[' or empty '[]' / '[^]' would match nothing (returns '(?!)')
      but instead we raise ValueError.
    """

    regex_parts = ["^"]
    i = 0
    n = len(pattern)

    while i < n:
        char = pattern[i]

        # 1. Standard SQL Wildcards
        if char == "%":
            regex_parts.append(".*")
            i += 1
        elif char == "_":
            regex_parts.append(".")
            i += 1

        # 2. T-SQL Bracket Character Sets / Ranges
        elif char == "[":
            # Find the closing ']'
            # Note: In T-SQL, '[]]' matches a literal ']' because the first ']'
            # immediately after '[' or '[^' is treated as a literal character.
            search_start = i + 1
            if search_start < n and pattern[search_start] == "^":
                search_start += 1
            if search_start < n and pattern[search_start] == "]":
                search_start += 1

            close_idx = pattern.find("]", search_start)

            # Unclosed '[' or empty '[]' / '[^]' never matches anything in SQL
            # Server
            if close_idx == -1 or close_idx == i + 1:
                # return re.compile(r"(?!)")
                raise ValueError(
                    f"SQL LIKE pattern {pattern!r} has an unclosed square "
                    "bracket and would not match anything"
                )

            content = pattern[i + 1 : close_idx]
            if content == "^":
                # return re.compile(r"(?!)")
                raise ValueError(
                    f"SQL LIKE pattern {pattern!r} contains '[^]' which would "
                    "not match anything"
                )

            regex_parts.append(_parse_tsql_brackets(content))
            i = close_idx + 1

        # 3. Literal characters (including unescaped ']', '*', '?', '#', '\')
        else:
            regex_parts.append(regex.escape(char))
            i += 1

    regex_parts.append("$")
    return "".join(regex_parts)


def _parse_tsql_brackets(content: str) -> str:
    """
    Translates the inside of a T-SQL [...] block to a Python regex character
    class.
    """
    negate = False
    if content.startswith("^"):
        negate = True
        content = content[1:]

    # Single character inside brackets (e.g., [%], [_], [[], []]) is a literal
    # escape
    if len(content) == 1 and not negate:
        return regex.escape(content)

    escaped_parts = []
    idx = 0
    length = len(content)

    while idx < length:
        c = content[idx]

        # Preserve valid ranges like 'a-z' or '0-9'
        if idx + 2 < length and content[idx + 1] == "-":
            start_c = content[idx]
            end_c = content[idx + 2]
            # In T-SQL, if start > end (e.g., [z-a]), the range matches nothing
            if ord(start_c) > ord(end_c):
                idx += 3
                continue
            escaped_parts.append(
                f"{_escape_in_class(start_c)}-{_escape_in_class(end_c)}"
            )
            idx += 3
        else:
            escaped_parts.append(_escape_in_class(c))
            idx += 1

    if not escaped_parts:
        # e.g., [z-a] had no valid characters; [^z-a] matches any single
        # character
        return "." if negate else r"(?!)"

    prefix = "^" if negate else ""
    return f"[{prefix}{''.join(escaped_parts)}]"


def _escape_in_class(char: str) -> str:
    """
    Escapes characters that have special meaning inside Python's [...] regex
    set.
    """
    if char in ("\\", "]", "^", "-", "["):
        return "\\" + char
    return char


def get_full_regex(filterdict: dict[str, Any]) -> str:
    """
    Reads a filter config dictionary, finding a variety of ways to express
    text search patterns, and combining them into a single regex.
    """
    patterns: list[str] = []
    patterns.extend(
        literal_to_regex(x)
        for x in read_strlist(filterdict, FilterValueKeys.KEYWORD_LITERAL)
    )
    patterns.extend(
        literal_at_word_boundaries_to_regex(x)
        for x in read_strlist(
            filterdict, FilterValueKeys.KEYWORD_LITERAL_AT_WORD_BOUNDARIES
        )
    )
    patterns.extend(
        sql_like_to_regex(x)
        for x in read_strlist(filterdict, FilterValueKeys.SQL_LIKE)
    )
    patterns.extend(
        # Directly specified regular expression(s).
        read_strlist(filterdict, FilterValueKeys.REGEX)
    )
    if patterns:
        return regex_or(*patterns)
    else:
        return None


# =============================================================================
# Core functionality
# =============================================================================


def load_questions(q_filename: list[str]) -> dict[str, Any]:
    """
    Load questions from one or more TOML files.
    """
    # Load them
    questions = {}
    for filename in q_filename:
        log.info("Reading question file: %s", filename)
        newq = read_toml_config(filename)
        for k in newq:
            if k in questions:
                raise ValueError(f"File {filename} contains duplicate key {k}")
        questions.update(newq)
    log.debug("Questions:\n%s", json.dumps(questions, indent=JSON_INDENT))

    # Check them, and set some defaults
    for qname, q in questions.items():
        if QuestionKeys.TYPE not in q:
            raise ValueError(
                f"Question {qname} is missing key {QuestionKeys.TYPE}"
            )
        if QuestionKeys.INSTRUCTIONS not in q:
            raise ValueError(
                f"Question {qname} is missing key {QuestionKeys.INSTRUCTIONS}"
            )
        if QuestionKeys.CRITERIA not in q:
            log.info(
                "Question %s is missing key '%s' "
                "(not mandatory but may reduce performance)",
                qname,
                QuestionKeys.CRITERIA,
            )
        if QuestionKeys.MODEL not in q:
            q[QuestionKeys.MODEL] = None
        q[QuestionKeys._FILTER_INCLUDE_REGEX] = None
        q[QuestionKeys._FILTER_INCLUDE_COMPILED_REGEX] = None
        q[QuestionKeys._FILTER_EXCLUDE_REGEX] = None
        q[QuestionKeys._FILTER_EXCLUDE_COMPILED_REGEX] = None

    # Set up filters
    for qname, q in questions.items():
        filters = q.get(QuestionKeys.FILTERS)
        if filters is None:
            continue
        if FilterTypeKeys.INCLUDE in filters:
            full_regex = get_full_regex(filters[FilterTypeKeys.INCLUDE])
            if full_regex:
                q[QuestionKeys._FILTER_INCLUDE_REGEX] = full_regex
                q[QuestionKeys._FILTER_INCLUDE_COMPILED_REGEX] = compile_regex(
                    full_regex
                )
                log.debug(
                    "For %s, adding inclusion regex: %s", qname, full_regex
                )
        if FilterTypeKeys.EXCLUDE in filters:
            full_regex = get_full_regex(filters[FilterTypeKeys.EXCLUDE])
            if full_regex:
                q[QuestionKeys._FILTER_EXCLUDE_REGEX] = full_regex
                q[QuestionKeys._FILTER_EXCLUDE_COMPILED_REGEX] = compile_regex(
                    full_regex
                )
                log.debug(
                    "For %s, adding exclusion regex: %s", qname, full_regex
                )

    return questions


def get_model_name(questions: dict[str, Any], default_model: str) -> str:
    """
    Decide on a specific LLM. All questions must agree or not suggest a model.
    If and only if none suggest a model, the default is used.
    """
    q_models = set(
        question.get(QuestionKeys.MODEL) for question in questions.values()
    )
    q_models.discard(None)
    if len(q_models) > 1:
        raise ValueError(
            f"The questions require more than one model: {q_models}. "
            "Re-run with only compatible questions together."
        )
    elif len(q_models) == 0:
        log.info("Questions do not specify a model; using default.")
        return default_model
    else:
        return q_models.pop()


def get_tokenizer_name(
    questions: dict[str, Any], default_tokenizer: str, model_in_use: str
) -> str:
    """
    Decide on a specific tokenizer. All questions must agree or not suggest a
    tokenizer. If and only if none suggest a tokenizer, the default is used,
    which is the manually specified tokenizer (if there is one) or the
    tokenizer associated with the model in use (a sensible choice).
    """
    q_tokenizers = set(
        question.get(QuestionKeys.TOKENIZER) for question in questions.values()
    )
    q_tokenizers.discard(None)
    if len(q_tokenizers) > 1:
        raise ValueError(
            f"The questions require more than one tokenizer: {q_tokenizers}. "
            "Re-run with only compatible questions together."
        )
    elif len(q_tokenizers) == 0:
        if default_tokenizer:
            log.info(
                "Questions do not specify a tokenizer; using command-line "
                "choice for tokenizer."
            )
            return default_tokenizer
        else:
            log.info(
                "Questions do not specify a tokenizer; using model's "
                "preference."
            )
            return model_in_use
    else:
        return q_tokenizers.pop()


def gen_doc_text(
    doc_filenames: list[str],
) -> Generator[tuple[str, str], None, None]:
    """
    Generate (text, filename) pairs from a list of document filenames.
    """
    for fname in doc_filenames:
        with open(fname, "r", encoding="utf8") as infile:
            yield infile.read(), fname


def mk_decide(
    model_name: str, tokenizer_name: str = "", use_cpu: bool = False
) -> DecisionPipeline:
    """
    Set up the LLM decision model.

    Arguments:
        model_name:
            Name of pretrained LLM.
        tokenizer_name:
            Name of pretrained tokenizer. If left blank, the model name will be
            used; this loads an appropriate tokenizer.
        use_cpu:
            Force the model onto the CPU (not GPU).
    """
    tokenizer_name = tokenizer_name or model_name
    log.info("Creating tokenizer: %s...", tokenizer_name)
    tokenizer = AutoTokenizer.from_pretrained(tokenizer_name)

    log.info(f"Creating decision model: {model_name}...")
    kwargs = dict(
        model=model_name,
        trust_remote_code=True,
        tokenizer=tokenizer,
    )

    if use_cpu:
        log.warning(
            "Using CPU, not GPU, for model %s, as requested; " "will be slow",
            model_name,
        )
        kwargs["device"] = -1  # -1 for CPU
    else:
        kwargs["device_map"] = "auto"
    print(">" * 79)
    decide = pipeline("decision", **kwargs)
    print("<" * 79)
    log.info(
        "- Decision model %s running on device %s",
        model_name,
        decide.model.device,
    )
    return decide


def classify(
    txtgen: Generator[tuple[str, str], None, None],
    questions: dict,
    outfile: TextIO,
    decide: Optional[DecisionPipeline],
    model_name: str = "",
    tokenizer_name: str = "",
) -> None:
    """
    Iterate through pieces of text (documents) and make decisions about them.

    Args:
        txtgen:
            Generator of (text, filename) pairs.
        questions:
            Our dictionary of questions.
        outfile:
            Output text stream to write.
        decide:
            Decision pipeline object.
        model_name:
            For metadata: name of our model.
        tokenizer_name:
            For metadata: name of our tokenizer.
    """
    results: list[dict[str, Any]] = []
    for text, input_filename in txtgen:
        log.info("Processing text from: %s", input_filename)

        # Set up the metadata.
        metadata = {
            MetadataKeys.INPUT_FILENAME: input_filename,
        }

        # Apply relevant filters.
        relevant_questions = {}
        meta_qfilters = {}
        for qname, q in questions.items():
            # Establish inclusion/exclusion regexes.
            inc_regex = q.get(QuestionKeys._FILTER_INCLUDE_COMPILED_REGEX)
            exc_regex = q.get(QuestionKeys._FILTER_EXCLUDE_COMPILED_REGEX)
            has_filter = bool(inc_regex or exc_regex)
            meta_thisq = {
                MetadataQuestionKeys.HAS_FILTER: has_filter,
                # Reproducing the actual regexes is overkill for real use.
                # We're just doing it here for debugging.
            }
            if has_filter:
                meta_thisq[MetadataQuestionKeys.FILTER_INCLUDE_REGEX] = q.get(
                    QuestionKeys._FILTER_INCLUDE_REGEX
                )
                meta_thisq[MetadataQuestionKeys.FILTER_EXCLUDE_REGEX] = q.get(
                    QuestionKeys._FILTER_EXCLUDE_REGEX
                )

            # Check if the text passes the filters.
            passed_filter = True
            filter_start_pos_one_based: int = None
            if inc_regex:
                im = inc_regex.search(text)
                if im:
                    filter_start_pos_one_based = im.start() + 1  # one-based
                else:
                    passed_filter = False
            if passed_filter and exc_regex:
                if exc_regex.search(text):
                    passed_filter = False
                    filter_start_pos_one_based = None

            # Deal with the filtering results.
            meta_thisq[MetadataQuestionKeys.PASSED_FILTER] = passed_filter
            if passed_filter:
                meta_thisq[MetadataQuestionKeys.FILTER_START_POS_ONE_BASED] = (
                    filter_start_pos_one_based
                )
                # This is now a relevant question.
                # But only some attributes are permitted by the LLM:
                # type, instructions, and (if present) criteria.
                relevant_questions[qname] = {
                    QuestionKeys.TYPE: q[QuestionKeys.TYPE],
                    QuestionKeys.INSTRUCTIONS: q[QuestionKeys.INSTRUCTIONS],
                }
                if QuestionKeys.CRITERIA in q:
                    relevant_questions[qname][QuestionKeys.CRITERIA] = q[
                        QuestionKeys.CRITERIA
                    ]
            meta_qfilters[qname] = meta_thisq

        # Finish off the metadata.
        metadata[MetadataKeys.QUESTION_FILTERS] = meta_qfilters

        # We only proceed to the LLM if we have relevant questions.
        if relevant_questions:
            t0 = get_now_utc_pendulum()
            if decide is None:
                log.warning("Debugging mode: skipping LLM")
                newresults = {}
                elapsed_sec = 0
            else:
                newresults = decide(
                    {"state": text, "questions": relevant_questions}
                )
                t1 = get_now_utc_pendulum()
                elapsed_sec = (t1 - t0).total_seconds()
            log.debug("... took %f s", elapsed_sec)

            # Complete the metadata and create the results object.
            metadata[MetadataKeys.TOKENIZER] = tokenizer_name
            # ... str(decide.tokenizer) is also possible, but quite verbose
            # ... The tokenizer matters.
            metadata[MetadataKeys.LLM_NAME] = model_name
            # ... I have not found a way to get the model name back out of the
            # "decide" object; str(decide) is extremely verbose.
            metadata[MetadataKeys.LLM_START_TIME_UTC] = t0.strftime(
                DATEFORMAT_NOTZ_PRECISE
            )
            metadata[MetadataKeys.LLM_TIME_TAKEN_S] = elapsed_sec
        else:
            newresults = {}

        # Finish the results
        results.append(
            {ResultKeys.METADATA: metadata, ResultKeys.RESULTS: newresults}
        )

    # Deal with the final results (in this demo case, just write them out).
    print(json.dumps(results, indent=JSON_INDENT), file=outfile)


def run_classification(
    q_filenames: list[str],
    doc_filenames: list[str],
    out_filename: str,
    default_model: str,
    default_tokenizer: str = "",
    use_cpu: bool = False,
    debug_skip_llm: bool = False,
    debug_force_model: bool = False,
    debug_force_tokenizer: bool = False,
) -> None:
    """
    Set up file processing and then call the classify function.

    Args:
        q_filenames
            List of question TOML files.
        doc_filenames
            List of input text document filenames.
        out_filename:
            Filename to which to write output.
        default_model:
            Default to this LLM if no questions specify a model.
        default_tokenizer:
            Default to this tokenizer if no questions specify one (BUT you are
            better off leaving this blank, which will select the tokenizer
            associated with the chosen model).
        use_cpu:
            Force the LLM onto the CPU (not GPU).
        debug_skip_llm:
            Don't actually call the LLM.
        debug_force_model:
            Use default_model, regardless of what the questions want.
        debug_force_tokenizer:
            Use default_tokenizer, regardless of what the questions want.
    """
    log.debug("Question filenames (%d): %s", len(q_filenames), q_filenames)
    log.debug("Document filenames (%d): %s", len(doc_filenames), doc_filenames)
    log.info("Output filename: %s", out_filename)

    log.info("Loading questions...")
    questions = load_questions(q_filenames)
    log.info("%d questions loaded", len(questions))

    log.info("Setting up document generator...")
    txtgen = gen_doc_text(doc_filenames)

    # Pick model
    model_name = get_model_name(questions, default_model)
    if debug_force_model and default_model != model_name:
        log.warning(
            "Forcing model to %s despite the questions' wishes",
            default_model,
        )
        model_name = default_model

    # Pick tokenizer
    tokenizer_name = get_tokenizer_name(
        questions=questions,
        default_tokenizer=default_tokenizer,
        model_in_use=model_name,
    )
    if debug_force_tokenizer and default_tokenizer != tokenizer_name:
        log.warning(
            "Forcing tokenizer to %s despite the questions' wishes",
            default_tokenizer,
        )
        tokenizer_name = default_tokenizer

    # Create decision pipeline.
    if debug_skip_llm:
        decide = None
    else:
        decide = mk_decide(model_name, tokenizer_name, use_cpu)

    # Do the work.
    with open(out_filename, "w") as outfile:
        classify(
            txtgen=txtgen,
            questions=questions,
            outfile=outfile,
            decide=decide,
            model_name=model_name,
            tokenizer_name=tokenizer_name,
        )


# =============================================================================
# Command-line entry point
# =============================================================================


def main() -> None:
    """
    Command-line entry point.
    """
    parser = argparse.ArgumentParser(
        description="Basic file-based classification framework",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--questions",
        nargs="+",
        help="Filename(s) of files containing questions in TOML format.",
        required=True,
    )
    parser.add_argument(
        "--documents",
        nargs="+",
        help="Filename(s) of plain-text documents to classify.",
        required=True,
    )
    parser.add_argument(
        "--output",
        help="Output filename; will be in JSON format.",
        required=True,
    )
    parser.add_argument(
        "--model",
        help="Name of decision LLM, if all questions are agnostic.",
        default="autotrust/GEV-26B-Decide",
    )
    parser.add_argument(
        "--tokenizer",
        help="Name of tokenizer, if all questions are agnostic and you wish "
        "to override a sensible default choice.",
        default="",
    )
    parser.add_argument(
        "--cpu",
        action="store_true",
        help="Force the LLM to use CPU, not GPU. Pick this to try models "
        "too large for your GPU's VRAM, but expect very slow performance",
    )
    parser.add_argument(
        "--debug_skip_llm",
        action="store_true",
        help="Run the framework without using an LLM. Debugging only.",
    )
    parser.add_argument(
        "--debug_force_model",
        action="store_true",
        help="Enforce the model from the --model parameter, regardless of "
        "what the questions want.",
    )
    parser.add_argument(
        "--debug_force_tokenizer",
        action="store_true",
        help="Enforce the tokenizer from the --tokenizer parameter, "
        "regardless of what the questions want.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Be verbose.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.WARN)  # for other modules
    log.setLevel(logging.DEBUG if args.verbose else logging.INFO)  # for ours
    run_classification(
        q_filenames=args.questions,
        doc_filenames=args.documents,
        out_filename=args.output,
        default_model=args.model,
        default_tokenizer=args.tokenizer,
        use_cpu=args.cpu,
        debug_skip_llm=args.debug_skip_llm,
        debug_force_model=args.debug_force_model,
        debug_force_tokenizer=args.debug_force_tokenizer,
    )


if __name__ == "__main__":
    main()
