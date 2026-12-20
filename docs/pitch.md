# Khet Rakhwala (खेत रखवाला): pitch

**The night guard for your field.** It tells a farmer in spoken Hindi, the same evening, if frost is coming and what to do.

## Problem

Frost hits North India in December and January, when mustard, potato and chickpea are flowering or filling. In January 2023 frost damaged mustard across [Mahendragarh, Haryana](https://www.tribuneindia.com/news/haryana/frost-damages-90-mustard-in-mahendragarh-471990). Light irrigation that evening helps, so the warning is only useful if it arrives in time and is easy to act on.

## Who it is for

A small farmer in Haryana, Punjab, Rajasthan, western Uttar Pradesh or northern Madhya Pradesh who owns a basic Android phone and would rather talk than type.

## How it fits a farmer's day

1. **Once:** say the village, crop and stage.
2. **Every evening from 4 pm:** the app checks that field. If frost is likely, the phone shows a notification. If not, it stays quiet.
3. **Any time:** ask a question by voice.
4. **One tap:** send the warning to neighbours on WhatsApp.

## Why farmers could trust it

- The risk rule is fixed and open to inspection. The AI model does not decide it.
- Every measure shows its source: IMD, or a state agriculture department.
- Where experts disagree, as they do about smoke, it says so.

## What is ready, and what is not

| Ready now | Needed before real farmers rely on it |
|---|---|
| Voice onboarding, warning, follow-up questions, three-night view | Field test with farmers, and review of the advice by an agronomist |
| Evening notification and WhatsApp sharing | Hosting on a public HTTPS address, so phones can reach it |
| Frost rule, consistent with the January 2023 Hisar cold spell | Comparison with frost records from more places and winters |
| Seven crop groups, Hindi | Punjabi, Haryanvi and Rajasthani speech |
| Local storage for one machine | Database, encryption, consent and a way to delete a profile |

## Plan

1. **This winter:** pilot with one Krishi Vigyan Kendra and a small group of farmers. Measure how many warnings were right, how many frosts were missed, and how many farmers acted.
2. **Next:** host it on AWS. The evening check becomes a scheduled Lambda function, profiles move to DynamoDB, and the same Strands agent runs with a hosted model.
3. **Then:** phone calls for farmers without smartphones, and more weather risks that need same-day action, such as hail and heat during grain filling.

## Who could pay

Farmers should not have to. Possible partners are farmer producer organisations, state agriculture departments, crop insurers and input companies. None has been approached yet.
