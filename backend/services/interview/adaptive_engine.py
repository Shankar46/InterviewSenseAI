# backend/services/interview/adaptive_engine.py
import logging
import uuid
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

DECISION_CORE_QUESTION = "CORE_QUESTION"
DECISION_CLARIFY = "CLARIFY"
DECISION_FOLLOW_UP = "FOLLOW_UP"
DECISION_DEEP_DIVE = "DEEP_DIVE"
DECISION_PRACTICAL_SCENARIO = "PRACTICAL_SCENARIO"
DECISION_CODING_CHALLENGE = "CODING_CHALLENGE"
DECISION_MOVE_TO_NEXT_SKILL = "MOVE_TO_NEXT_SKILL"

# Default question templates per stage and skill
_SKILL_QUESTION_BANKS: Dict[str, List[Dict[str, str]]] = {
    "Behavioral Judgment": [
        {"type": "fundamental", "text": "Tell me about a difficult decision you made with incomplete information. What did you consider, and what happened?"},
        {"type": "practical", "text": "A teammate disagrees with your approach shortly before a deadline. How would you work through the disagreement?"},
        {"type": "deep_dive", "text": "Looking back at a difficult decision, what evidence would make you change your choice?"},
    ],
    "Communication": [
        {"type": "fundamental", "text": "Tell me about a time you explained a complex idea to someone with a different background."},
        {"type": "practical", "text": "How would you explain a project delay to a stakeholder who expected delivery today?"},
        {"type": "deep_dive", "text": "How do you check whether your explanation has been understood without making assumptions?"},
    ],
    "Ownership": [
        {"type": "fundamental", "text": "Describe a mistake or missed commitment you took responsibility for. What did you do next?"},
        {"type": "practical", "text": "You notice a serious issue outside your assigned work just before release. How do you respond?"},
        {"type": "deep_dive", "text": "How do you balance taking ownership with escalating a risk you cannot resolve alone?"},
    ],
    "Python": [
        {"type": "fundamental", "text": "Explain the difference between mutable and immutable objects in Python and give examples of each."},
        {"type": "understanding", "text": "What happens when a mutable default argument is passed into a function in Python, and how do you avoid unintended side effects?"},
        {"type": "deep_dive", "text": "Explain Python's memory management model, including reference counting, cyclical garbage collection, and object interning."},
        {"type": "practical", "text": "Suppose a Python background service experiences unexpected high memory growth under load. How would you profile and diagnose the root cause?"},
        {"type": "engineering_depth", "text": "How would you design a high-throughput async processing pipeline in Python considering GIL constraints and I/O vs CPU bottlenecks?"},
    ],
    "SQL": [
        {"type": "fundamental", "text": "Explain the difference between WHERE and HAVING clauses, and how NULL values behave in SQL aggregations."},
        {"type": "understanding", "text": "What is the difference between an INNER JOIN, LEFT JOIN, and CROSS JOIN, and when can a LEFT JOIN result in unintended row duplication?"},
        {"type": "deep_dive", "text": "Explain how B-tree indexes function in relational databases and what factors cause an engine to ignore an index during query execution."},
        {"type": "practical", "text": "You notice an analytical query on a 50-million row table takes 45 seconds to finish. Walk through your step-by-step optimization methodology."},
        {"type": "engineering_depth", "text": "Explain ACID isolation levels, dirty reads, non-repeatable reads, phantom reads, and how MVCC prevents locking overhead."},
    ],
    "Data Structures": [
        {"type": "fundamental", "text": "Explain the difference between an Array and a Linked List in terms of memory layout and algorithmic complexity."},
        {"type": "understanding", "text": "How does a Hash Table handle hash collisions, and what causes worst-case O(N) lookup degradation?"},
        {"type": "deep_dive", "text": "Compare Balanced Binary Search Trees (like Red-Black Trees) with Hash Maps for range queries and ordered traversals."},
        {"type": "practical", "text": "How would you design an LRU (Least Recently Used) Cache with O(1) get and put operations?"},
        {"type": "engineering_depth", "text": "Describe the operational mechanics and invariant preservation of a Trie vs Radix Tree when searching prefixes in large datasets."},
    ],
    "System Design": [
        {"type": "fundamental", "text": "Explain the CAP theorem and the trade-offs between consistency and availability in network partitions."},
        {"type": "understanding", "text": "What is the difference between horizontal and vertical scaling, and how does consistent hashing solve distributed caching imbalances?"},
        {"type": "deep_dive", "text": "Explain database replication strategies (Master-Replica vs Multi-Master) and how read-your-own-writes consistency is achieved."},
        {"type": "practical", "text": "Walk through the high-level architecture for a URL shortening service like TinyURL handling 10,000 requests per second."},
        {"type": "engineering_depth", "text": "How do you handle idempotent writes in a distributed payment system experiencing sporadic network timeouts?"},
    ],
    "Machine Learning": [
        {"type": "fundamental", "text": "Explain the bias-variance tradeoff and how regularization (L1 vs L2) impacts model weights."},
        {"type": "understanding", "text": "What is the difference between Precision and Recall, and how do you choose an evaluation metric for an imbalanced fraud detection problem?"},
        {"type": "deep_dive", "text": "Explain how Gradient Boosting differs conceptually from Random Forests, particularly regarding sequential error correction."},
        {"type": "practical", "text": "A trained model achieves 99% accuracy on validation data but drops to 62% in production. What diagnostic steps would you execute?"},
        {"type": "engineering_depth", "text": "How would you architect a real-time feature store and low-latency inference service for model scoring?"},
    ],
}


class AdaptiveEngine:
    """
    Decides the next question dynamically based on candidate performance,
    competency priorities, and depth tested.
    """

    def get_initial_question(self, competencies: List[Dict[str, Any]]) -> Dict[str, Any]:
        primary_comp = competencies[0] if competencies else {"skill": "Problem Solving", "target_depth": "intermediate"}
        skill = primary_comp["skill"]
        return self._generate_question_for_skill(skill, stage="fundamental")

    def decide_next_action(
        self,
        competencies: List[Dict[str, Any]],
        question_events: List[Dict[str, Any]],
        last_eval: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Evaluate recent performance and return:
        - action: DECISION_*
        - next_question: Dict[str, Any] or None (if completed)
        - target_skill: str
        """
        if not question_events:
            return {"action": DECISION_CORE_QUESTION, "next_question": self.get_initial_question(competencies)}

        last_event = question_events[-1]
        current_skill = last_event.get("skill", "General")
        score = last_eval.get("score", 7)
        depth = last_eval.get("depth", 6)
        gaps = last_eval.get("gaps", [])
        follow_up_needed = last_eval.get("follow_up_needed", False)

        # Count questions asked for current skill
        skill_events = [e for e in question_events if e.get("skill") == current_skill]
        skill_count = len(skill_events)

        # Rule 1: Weak answer or explicit gap -> Probe the gap (if not already probed)
        if (score < 6 or follow_up_needed) and skill_count < 3:
            reason = last_eval.get("follow_up_reason") or (gaps[0] if gaps else "Probe deeper on prerequisites")
            probe_question = {
                "question_id": f"q_{uuid.uuid4().hex[:8]}",
                "skill": current_skill,
                "type": "follow_up",
                "parent_question_id": last_event.get("question_id"),
                "text": f"Following up on your answer: {reason}. Can you elaborate on the specific behavior or underlying invariant here?",
            }
            return {
                "action": DECISION_FOLLOW_UP,
                "next_question": probe_question,
                "target_skill": current_skill,
                "reason": reason,
            }

        # Rule 2: Strong answer (score >= 7) and skill not yet deep-dived
        if score >= 7 and skill_count < 3:
            next_stage = "practical" if skill_count == 1 else "deep_dive"
            q = self._generate_question_for_skill(current_skill, stage=next_stage)
            action = DECISION_PRACTICAL_SCENARIO if next_stage == "practical" else DECISION_DEEP_DIVE
            return {
                "action": action,
                "next_question": q,
                "target_skill": current_skill,
                "reason": "Demonstrated solid fundamentals; increasing technical depth.",
            }

        # Rule 3: Current skill quota fulfilled or candidate struggled twice -> Move to next skill
        remaining_skills = [
            c["skill"] for c in competencies
            if not any(e.get("skill") == c["skill"] for e in question_events)
        ]

        if remaining_skills:
            next_skill = remaining_skills[0]
            q = self._generate_question_for_skill(next_skill, stage="fundamental")
            return {
                "action": DECISION_MOVE_TO_NEXT_SKILL,
                "next_question": q,
                "target_skill": next_skill,
                "reason": f"Completed competency assessment for {current_skill}. Progressing to {next_skill}.",
            }

        # Total questions cap check (default 6 to 10 total adaptive questions)
        if len(question_events) >= 6:
            return {
                "action": "COMPLETED",
                "next_question": None,
                "target_skill": current_skill,
                "reason": "All competencies evaluated across target depth.",
            }

        # Default fallback: pick highest priority competency for a practical scenario
        pick_skill = competencies[0]["skill"] if competencies else "General Engineering"
        q = self._generate_question_for_skill(pick_skill, stage="practical")
        return {
            "action": DECISION_PRACTICAL_SCENARIO,
            "next_question": q,
            "target_skill": pick_skill,
            "reason": "Concluding with practical scenario.",
        }

    def _generate_question_for_skill(self, skill: str, stage: str = "fundamental") -> Dict[str, Any]:
        bank = _SKILL_QUESTION_BANKS.get(skill)
        q_id = f"q_{uuid.uuid4().hex[:8]}"

        if bank:
            matched = [q for q in bank if q["type"] == stage]
            chosen = matched[0] if matched else bank[0]
            return {
                "question_id": q_id,
                "skill": skill,
                "type": chosen["type"],
                "text": chosen["text"],
            }

        # Fallback question generation for other skills
        questions_by_stage = {
            "fundamental": f"What are the core principles and operational mechanisms of {skill}?",
            "understanding": f"How does {skill} handle state management and error propagation?",
            "practical": f"Describe a real-world production scenario where you had to debug an issue involving {skill}.",
            "deep_dive": f"What are the internal performance trade-offs and scaling constraints when using {skill}?",
        }
        return {
            "question_id": q_id,
            "skill": skill,
            "type": stage,
            "text": questions_by_stage.get(stage, questions_by_stage["fundamental"]),
        }
