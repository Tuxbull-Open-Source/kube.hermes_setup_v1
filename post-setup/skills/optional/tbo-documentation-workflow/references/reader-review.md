# Review without the author's context

The goal is to find the first point where a reader must guess. Use a reviewer with the intended background who has not seen the drafting conversation. A second agent can simulate a reader; identify it as a simulation, not a human usability study. If no independent reviewer is available, label a self-review as such.

## Prepare a fair test

Give the reviewer the candidate text, intended audience, realistic starting state, task and only the resources the eventual reader may use. Do not provide the answer key, hidden prerequisites or the author's explanations. Reviewers must be authorized to see the material. Remove private data first; do not send confidential drafts to outside services.

Keep a separate acceptance note: the correct path for that version, required inputs, expected outcome, forbidden effects and conditions for stopping. Do not score a reviewer against an unstated product assumption. If the right answer is not established, record an evidence gap.

## Ask for a walkthrough, not a confidence score

Ask the reviewer to describe, without executing anything:

1. Who should use this page, and which version and starting state does it cover?
2. What must be ready before step one? Where and as whom would you act?
3. Which values must you supply? Which option applies to your case, and why?
4. What is the first consequential action? What would make you stop? How would you preserve access or recover?
5. How would you distinguish success from a misleadingly successful command?
6. Which exact passage required you to guess, and what would you ask the author?

Choose relevant questions only. Test a normal path and a plausible wrong turn. For high-impact guidance include an interrupted step or missing recovery prerequisite. Keep all tasks within the reader's authorized scope.

## Decide what to change

| Finding | Decision |
| --- | --- |
| Wrong target, accidental disclosure, unsafe sequence, missing recovery boundary or misleading success condition | Block affected use or publication. Fix the specific passage and retest. |
| Reader cannot complete a required step or choose a supported version | Identify the missing fact or branch. Withhold the affected readiness claim until resolved. |
| Optional context, repetition or minor style issue | Improve proportionately without changing technical meaning. |

Record the passage, the reader's interpretation, the intended action and the difference. Distinguish a missing explanation from an incorrect instruction. If the reviewer guessed correctly from personal experience, the omission still exists. Do not compensate by giving the reviewer private hints.

### When the reader guesses correctly

Ask where the reader found the answer. A prerequisite explicitly stated in the audience definition can be assumed. A deployment-specific choice cannot. If the reader guessed a required fact, classify the omission by the consequence of guessing wrong:

- **Unsafe:** the wrong choice could affect another system, expose data or cut off recovery. Block the affected procedure until the choice and a pre-action check are explicit.
- **Incomplete:** the wrong choice prevents completion without material harm. Flag the missing instruction and withhold the claim that the guide is self-contained.
- **Editorial:** the detail is optional for the defined audience and cannot change the outcome. Suggest it only if it helps.

After a material edit, repeat the affected path using a fresh reader or a different case. State which revision each review covered. Do not count an earlier review as proof of the current draft. Report unresolved findings and required approvals before handoff.
