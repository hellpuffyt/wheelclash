# Security

Use GitHub's private vulnerability reporting: the **Security** tab of this repository, then
**Report a vulnerability**. Please do not open a public issue for it. Only the latest version gets
fixes.

wheelclash reads the metadata of an environment, looks at the files that it lists, and reads the
content of files that several packages claim. It writes nothing, opens no connection, starts no program,
imports nothing from the environment it checks and has no dependencies at run time.

What counts as a security problem: an environment that makes it do any of these things, that makes it
print terminal control characters, or that makes it open a file that a `RECORD` names outside the
environment.

Links are handled like this, because uv can install files as links to its cache:

- A shared file that is a link is followed and hashed, wherever it leads. Only whose hash it is gets reported.
- Metadata (`RECORD`, `METADATA`, `INSTALLER`, `direct_url.json`, `pyvenv.cfg`, `*.pth`) is opened only if it is
  a regular file whose real place is inside the environment. Otherwise it counts as "not checked". Two of
  them are links in a healthy uv environment, so they lead to no alarm: for `METADATA` the name comes from
  the folder, and a `.pth` file is only mentioned.
- A path in a `RECORD` that leads outside by its text is not looked up at all. If a folder in the environment
  is a link that leads outside, the link is resolved, and the files behind it are not opened.

There is no limit on the size of a `RECORD` or of a shared file. A hostile environment can make the
program slow, or make it use a lot of memory.

`python -m wheelclash` is started by Python itself. If you run it with the Python of an environment
that you do not trust, Python runs that environment's `.pth` files first. Install wheelclash somewhere
else and give it the path.
