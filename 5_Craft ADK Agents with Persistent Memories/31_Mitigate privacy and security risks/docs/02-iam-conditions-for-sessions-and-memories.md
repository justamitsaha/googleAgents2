# IAM Conditions for Sessions & Memory Bank

By default, Session and Memory IAM roles operate at project granularity. Use CEL **IAM Conditions** on users or service accounts to enforce per-user resource access:

## 1. Restrict Sessions (`aiplatform.googleapis.com/sessionUserId`)
```bash
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
    --member="user:userA@gmail.com" \
    --role="roles/aiplatform.sessionViewer" \
    --condition="title=Session Access Condition,expression=api.getAttribute('aiplatform.googleapis.com/sessionUserId', '') == 'userA'"
```

## 2. Restrict Memories (`aiplatform.googleapis.com/memoryScope`)
```bash
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
    --member="user:userA@gmail.com" \
    --role="roles/aiplatform.sessionViewer" \
    --condition="title=Memory Access Condition,expression=api.getAttribute('aiplatform.googleapis.com/memoryScope', {}) == {'userId': 'userA'}"
```
