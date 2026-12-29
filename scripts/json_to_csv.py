# Script to prepare JSON data files to be imported into AirTable as CSV

import pandas as pd
from datetime import datetime

media_types = ['movie', 'series', 'standup']

for media_type in media_types:

    df = pd.read_json(f'_data/{media_type}_data.json')

    # Swap rows and columns such that every row is a movie
    df_transposed = df.transpose()

    credit = 'creator' if media_type == 'series' else 'director'
    top_precedence_cols = ["title", "rating", "year", "genre", "description", credit, "stars"]
    desired_column_order = top_precedence_cols + [col for col in df_transposed.columns if col not in top_precedence_cols]
    df_transposed = df_transposed[desired_column_order]

    def remove_brackets(data):
        if isinstance(data, str):
            return data.replace('[', '').replace(']', '').replace('"', '')
        if isinstance(data, list):
            return ', '.join(map(str, data)).replace('[', '').replace(']', '').replace('"', '')
        return data

    cleanup_columns = ['genre', 'languages', 'stars', credit]
    for k in cleanup_columns:
        df_transposed[k] = df_transposed[k].apply(remove_brackets)

    current_datetime = datetime.now().strftime('%Y_%m_%d-%H_%M')

    output_filename = f'{media_type}_csv_{current_datetime}.csv'

    df_transposed.to_csv(output_filename, index=False)
