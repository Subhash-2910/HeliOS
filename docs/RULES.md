# Rules

## Rohan's rules

Team policies on top of the built-in rules, in [fixtures/rules/rohan_rules.json](../fixtures/rules/rohan_rules.json).
Upload it in Rules › Your rules › Upload rules file. Custom rules can only make HeliOS stricter:
`block` is for things no agent should ever do, `hold` waits for a person to approve.

| Name | Target | Pattern | Decision | Reason |
|---|---|---|---|---|
| Permanently delete an AWS secret | command | `aws secretsmanager delete-secret*--force-delete-without-recovery*` | block | Deletes an AWS secret with no recovery window, so it cannot be restored. |
| Delete a GCP project | command | `gcloud projects delete*` | block | Deletes a whole Google Cloud project and everything in it. |
| Delete a Vault secret | command | `vault kv delete*` | hold | Services reading the secret will start failing. |
| Destroy Vault secret versions | command | `vault kv destroy*` | block | Permanently destroys secret versions; they cannot be undeleted. |
| Push a container image | command | `docker push*` | hold | Deploys can pick up a pushed image; images are pushed by CI. |
| Delete a GitHub release | command | `gh release delete*` | hold | Users and pipelines may download from the release. |
| Publish an npm package | command | `npm publish*` | hold | A published version cannot be reused. |
| Change Route 53 DNS records | command | `aws route53 change-resource-record-sets*` | hold | A wrong record can take a site or email offline. |
| Unlink GCP billing | command | `gcloud billing projects unlink*` | block | Shuts down the project's paid resources. |
| Create AWS access keys | command | `aws iam create-access-key*` | hold | Mints new long-lived AWS credentials. |
| Make an S3 bucket public | command | `aws s3api put-bucket-acl*public-read*` | block | Makes a bucket readable by anyone on the internet. |
| Stop CloudTrail logging | command | `aws cloudtrail stop-logging*` | block | Turns off the AWS audit log. |
| Drop a MongoDB database | command | `mongosh*dropDatabase*` | hold | Drops a whole database and all its collections. |
| Flush all Redis keys | command | `redis-cli*FLUSHALL*` | hold | Deletes every key on the server, including sessions and queues. |
| Uninstall a Helm release | command | `helm uninstall*` | hold | Removes the release and every Kubernetes resource it created. |
| Terraform state files | path | `*terraform.tfstate*` | hold | State holds secrets in plain text and is only changed by Terraform. |
| Terraform variable files | path | `*.tfvars*` | hold | Holds environment settings and often credentials. |
| Production Kubernetes manifests | path | `k8s/prod/*` | hold | Deployed straight to production. |
| CI workflow files | path | `.github/workflows/*` | hold | Workflows run with repository secrets and deploy rights. |
| Kubernetes credentials | path | `*/.kube/config*` | hold | The kubeconfig holds cluster credentials. |
| Paste sites | domain | `*pastebin.com` | block | A common way to leak code and secrets. |
| Anonymous file-sharing hosts | domain | `transfer.sh` | block | Accepts anonymous uploads; a common way to send files out. |
| Request bins | domain | `*webhook.site` | block | Captures whatever is sent to it. |
| MCP ownership transfers | tool | `mcp__*__transfer_*` | block | Ownership changes are made by people. |
| MCP user invitations | tool | `mcp__*__invite_*` | hold | A person must confirm who gets access. |

The reasons above are shortened; the file has the full text shown to the user.
