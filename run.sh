if [ -f config_test.yaml ]; then
    eval $(python - <<'EOF'
import yaml,shlex
cfg=yaml.safe_load(open("config_test.yaml"))
for k,v in cfg.items():
    if isinstance(v,str):
        print(f"export {k.upper()}={shlex.quote(v)}")
    else:
        print(f"export {k.upper()}={v}")
EOF
)
fi
# 运行主程序
python mcp_client.py