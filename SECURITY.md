# Security

Use GitHub's private vulnerability reporting: the **Security** tab of this repository, then
**Report a vulnerability**. Please do not open a public issue for it. Only the latest version gets
fixes.

wheelclash reads the metadata of an environment, looks at the files that it lists, and reads the
content of files that several packages claim. It writes nothing, opens no connection, starts no program,
imports nothing from the environment it checks and has no dependencies at run time.

What counts as a security problem: an environment that makes it do any of these things, that makes it
print terminal control characters, or that makes it open a file that a `RECORD` names outside the
environment. One exception is intended: if a file in the environment is itself a link, the target is
read, because uv can install files that way. Only the comparison of its hash is reported.

There is no limit on the size of a `RECORD` or of a shared file. A hostile environment can make the
program slow, or make it use a lot of memory.

`python -m wheelclash` is started by Python itself. If you run it with the Python of an environment
that you do not trust, Python runs that environment's `.pth` files first. Install wheelclash somewhere
else and give it the path.
