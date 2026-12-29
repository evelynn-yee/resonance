# A first experiment in five minutes

Start with **Distillery**. The exercise runs offline once dependencies are installed.
It uses a scripted response so that everyone can examine the same mistake.
Don't supply private text, provider keys or a model endpoint.

## On a development machine

Use Python 3.13 with pip and venv on Linux. From the root of a clean checkout:

```sh
cd apps/distillery
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
(
  set -eu
  lab=$(mktemp -d)
  export DATA_DIR="$lab/data" CONFIG_DIR="$lab/config"
  export ENABLE_OPENAI=no OPENAI_API_KEY='' LLAMA_ORIGIN='' LLAMA_KEY=''
  export OWNER_PASSWORD="$(python -c 'import secrets; print(secrets.token_hex(24))')"
  printf 'Temporary directory: %s\nLogin: owner\nLocal password: %s\n' "$lab" "$OWNER_PASSWORD"
  python -m uvicorn distillery.main:app --host 127.0.0.1 --port 8766 --no-access-log
)
```

Open [127.0.0.1:8766](http://127.0.0.1:8766). Use the temporary credentials
shown in your terminal. Keep them out of screenshots. Ctrl+C stops the server;
the printed directory contains the disposable library. Running the block again
creates a fresh library. For persistent Docker installs see [deployment](../deploy/README.md).

## Challenge the interpretation

1. On **Overview**, choose **Load Night Shift**. Inspect the four passages,
   select **Process new material**, review the request bodies and confirm.
2. In **Interpretations**, select the rough day and lens repair passages.
   Run synthesis on the pair. What is wrong with a rule that says Mira avoids advice?
3. Approve a reading only after checking its exception. In **Workshop**, draft
   an example. Change the situation: try a friend who explicitly wants help fixing
   a bicycle. Would Mira offer company, steps, or both?
4. Approve the edited example separately. In **Datasets**, preview the row,
   select it and download the ZIP. Look at the messages in `train.jsonl`.
   The lineage file stays with the operator, not in a public issue.

You've exercised the review process, **not** demonstrated that a model learned.
For the next step see [Forge's CPU rehearsal](../apps/forge/README.md).
To explore which events to retain, run **Check 18 cases** in the independent
[Observatory sandbox](../apps/observatory/README.md#scoring-sandbox-workflow).
No notebook worker or connector is needed. The [memory notebook](memory-first.md)
is unreleased and not in published Observatory 0.5.1.
