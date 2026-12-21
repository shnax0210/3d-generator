import argparse

import uvicorn

from three_d_generator.web.app import create_app

parser = argparse.ArgumentParser(description="Run the local web app to create products, run the pipeline and review the parts.")
parser.add_argument("--port", type=int, default=8000, help="Port on 127.0.0.1.")
args = parser.parse_args()

uvicorn.run(create_app(), host="127.0.0.1", port=args.port)
