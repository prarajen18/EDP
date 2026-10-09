import argparse


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--product-key", required=True)
    parser.add_argument("--environment", required=True)
    args = parser.parse_args()

    print(f"stage=bronze product={args.product_key} environment={args.environment}")


if __name__ == "__main__":
    main()
