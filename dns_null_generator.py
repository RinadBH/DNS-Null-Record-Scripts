#!/usr/bin/env python3
"""
Generate BIND9 DNS NULL record entries from any file.

This script can operate in two modes:
1. Single record mode: If no chunk size is specified and file <= 65KB,
   creates a single NULL record containing the entire file.
2. Split mode: If a chunk size is specified, splits the file into multiple
   NULL records with a metadata TXT record for reconstruction.

Usage:
    python3 dns_null_record.py <file> <record_name> [chunk_size]
"""

import sys
import os
import math

def read_file_to_bytes(filename):
    """
    Read a file and return its contents as bytes.

    Args:
        filename: Path to the file to read

    Returns:
        bytes: File contents

    Raises:
        SystemExit: If file doesn't exist or can't be read
    """
    if not os.path.exists(filename):
        print(f"Error: File '{filename}' not found", file=sys.stderr)
        sys.exit(1)

    try:
        with open(filename, 'rb') as f:
            return f.read()
    except Exception as e:
        print(f"Error reading file: {e}", file=sys.stderr)
        sys.exit(1)


def create_single_null_record(data, record_name):
    """
    Create a single BIND9 NULL record from binary data.

    Args:
        data: Binary data to encode
        record_name: DNS record name

    Returns:
        None (prints to stdout)
    """
    file_size = len(data)

    # Check if file is empty
    if file_size == 0:
        print("Error: File is empty", file=sys.stderr)
        sys.exit(1)

    print(f"; Single NULL record with {file_size} bytes", file=sys.stderr)

    # Convert to hex string for BIND zone file
    hex_string = data.hex().upper()

    # Create the NULL record line
    print(f"{record_name}\tIN\tNULL\t\\# {file_size} {hex_string}")


def split_data_into_chunks(data, chunk_size):
    """
    Split binary data into chunks for multiple DNS records.

    Args:
        data: Binary data to split
        chunk_size: Maximum bytes per chunk

    Returns:
        list: List of dictionaries containing chunk information
              Each dict has keys: 'index', 'size', 'hex'
    """
    chunks = []
    for i in range(0, len(data), chunk_size):
        chunk = data[i:i + chunk_size]
        hex_data = chunk.hex().upper()
        chunks.append({
            'index': len(chunks),
            'size': len(chunk),
            'hex': hex_data
        })

    return chunks


def generate_split_zone_entries(chunks, base_name):
    """
    Generate BIND9 zone file entries for split NULL records.

    Args:
        chunks: List of chunk dictionaries from split_data_into_chunks()
        base_name: Base name for chunk records

    Returns:
        None (prints to stdout)
    """
    print(f"; Total chunks: {len(chunks)}")
    print()

    # Metadata record stores the number of chunks for reconstruction
    print(f"meta.{base_name}\tIN\tTXT\t\"{len(chunks)}\"")
    print()

    # Individual chunk records
    for chunk in chunks:
        subdomain = f"{base_name}{chunk['index']}"
        print(f"{subdomain}\tIN\tNULL\t\\# {chunk['size']} {chunk['hex']}")


def main():
    """
    Main function to handle command-line arguments and orchestrate record generation.
    """
    # Maximum size for a single DNS NULL record (64KB - 1 byte)
    MAX_SINGLE_RECORD_SIZE = 65535

    # Parse command-line arguments
    if len(sys.argv) < 2:
        print("Usage: python3 dns_null_record.py <file> <record_name> [chunk_size]")
        print("\nExamples:")
        print("  # Single record mode (file must be <= 65KB)")
        print("  python3 dns_null_record.py data.bin Record-Name")
        print()
        print("  # Split mode (splits file into chunks)")
        print("  python3 dns_null_record.py large_file.bin my-chunk 2048")
        print()
        print("Note: Smaller chunk sizes (1024-2048 bytes) are recommended for DNS compatibility")
        sys.exit(1)

    filename = sys.argv[1]
    record_name = sys.argv[2] if len(sys.argv) > 2 else None
    chunk_size = int(sys.argv[3]) if len(sys.argv) > 3 else None

    # Validate that record_name is provided
    if record_name is None:
        print("Error: record_name is required", file=sys.stderr)
        print("Usage: python3 dns_null_record.py <file> <record_name> [chunk_size]", file=sys.stderr)
        sys.exit(1)

    # Read the file
    data = read_file_to_bytes(filename)
    file_size = len(data)

    # Determine operation mode
    if chunk_size is None or chunk_size == 0:
        # Single record mode
        if file_size > MAX_SINGLE_RECORD_SIZE:
            print(f"Error: File size is {file_size} bytes ({file_size/1024:.2f} KB)", file=sys.stderr)
            print(f"Maximum size for a single NULL record is {MAX_SINGLE_RECORD_SIZE} bytes ({MAX_SINGLE_RECORD_SIZE/1024:.2f} KB)", file=sys.stderr)
            print(f"Please specify a chunk_size argument to split the file into multiple records.", file=sys.stderr)
            print(f"\nExample: python3 dns_null_record.py {filename} my-record 2048", file=sys.stderr)
            sys.exit(1)

        # Use provided record name or default
        create_single_null_record(data, record_name)
    else:
        # Split mode
        print(f"; File size: {file_size} bytes", file=sys.stderr)
        print(f"; Chunk size: {chunk_size} bytes", file=sys.stderr)
        num_chunks = math.ceil(file_size / chunk_size)
        print(f"; Number of chunks: {num_chunks}", file=sys.stderr)
        print(file=sys.stderr)

        # Warn for large files
        if file_size > 10240:  # Warn if > 10KB
            print(f"WARNING: File is {file_size} bytes ({file_size/1024:.1f} KB)", file=sys.stderr)
            print("This will create many DNS records and may be impractical.", file=sys.stderr)
            print("Consider using a smaller file (< 5KB recommended) or larger chunk size\n", file=sys.stderr)

        # Split and generate zone entries
        chunks = split_data_into_chunks(data, chunk_size)
        generate_split_zone_entries(chunks, record_name)


if __name__ == "__main__":
    main()